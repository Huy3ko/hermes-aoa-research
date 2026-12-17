#!/usr/bin/env python3
"""Phase 7 lab worker (separate process, no LLM).

Writes versioned progress via CAS to the Interaction Core, reads typed control events
between steps, enforces a wall-time/step budget, and performs one idempotent external
action. Fault modes exist for controlled failure simulation (crash/hang/spin/membomb/
provider_stall).
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
import urllib.error
import urllib.request

def http(method, url, body=None, timeout=3.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {"error": str(e)}
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}


class Logger:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "a")

    def ev(self, **kw):
        kw["ts"] = round(time.time(), 6)
        self.f.write(json.dumps(kw, ensure_ascii=False) + "\n")
        self.f.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", required=True)  # http://127.0.0.1:PORT
    ap.add_argument("--task", required=True)
    ap.add_argument("--steps", type=int, default=5)
    ap.add_argument("--step-sec", type=float, default=0.5)
    ap.add_argument("--mode", default="normal",
                    choices=["normal", "spin", "crash", "crash_after_action", "hang", "membomb", "provider_stall"])
    ap.add_argument("--crash-at", type=int, default=2)
    ap.add_argument("--spin-iters", type=int, default=4000000)
    ap.add_argument("--budget-sec", type=float, default=300.0)
    ap.add_argument("--max-steps", type=int, default=1000)
    ap.add_argument("--provider-url", default="")
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--log", required=True)
    ap.add_argument("--owner", default="")
    ap.add_argument("--resume", action="store_true",
                    help="resume an existing task from its persisted version/step")
    args = ap.parse_args()
    base = args.core.rstrip("/")
    log = Logger(args.log)
    owner = args.owner or f"worker-{os.getpid()}"
    started = time.time()
    log.ev(kind="worker_start", pid=os.getpid(), task=args.task, mode=args.mode, owner=owner)

    # register (idempotent)
    code, r = http("POST", f"{base}/task",
                   {"task_id": args.task, "total_steps": args.steps,
                    "owner": None if args.resume else owner})
    if code not in (200, 201):
        log.ev(kind="error", where="register", code=code, resp=r)
        return 2
    if code == 201:
        log.ev(kind="registered", version=r.get("version"))
    else:
        log.ev(kind="existing_task", version=r.get("version"), current=r.get("progress_current"),
               status=r.get("status"))

    # claim ownership (prevents duplicate workers on the same task)
    code, r = http("POST", f"{base}/claim", {"task_id": args.task, "owner": owner})
    if code != 200:
        log.ev(kind="claim_refused", code=code, resp=r, owner=owner)
        return 3
    log.ev(kind="claimed", owner=owner)

    # fresh state
    code, st = http("GET", f"{base}/status?task_id={args.task}")
    if code != 200 or not st.get("known"):
        log.ev(kind="error", where="status", code=code, resp=st)
        return 2
    if st["status"] in ("done", "aborted", "failed"):
        log.ev(kind="already_terminal", status=st["status"])
        return 0
    version = st["version"]
    current = st["progress_current"]
    last_seq = 0
    # if resuming, skip controls already consumed
    code, ctr = http("GET", f"{base}/controls?task_id={args.task}&after_seq=0")
    if code == 200:
        consumed = [c["seq"] for c in ctr.get("controls", []) if c.get("consumed_at")]
        last_seq = max(consumed) if consumed else 0
    steps_taken = 0
    if st["status"] == "paused":
        version = _set_state(base, args.task, version, "running", log) or version
    elif st["status"] == "queued":
        code, r = http("POST", f"{base}/task/{args.task}/state",
                       {"expected_version": version, "status": "running", "summary": "worker started"})
        if code == 200:
            version = r["version"]
            log.ev(kind="state", status="running", version=version)

    def mark(status, summary):
        nonlocal version
        code, r = http("POST", f"{base}/task/{args.task}/state",
                       {"expected_version": version, "status": status, "summary": summary})
        if code == 200:
            version = r["version"]
            log.ev(kind="state", status=status, summary=summary, version=version)
        else:
            log.ev(kind="state_conflict", status=status, code=code, resp=r)
        return code

    step = current
    while step < args.steps:
        # budget checks
        elapsed = time.time() - started
        if elapsed > args.budget_sec:
            log.ev(kind="budget_exceeded", which="wall", elapsed=round(elapsed, 3), limit=args.budget_sec)
            mark("failed", "budget_exceeded:wall")
            return 0
        if steps_taken >= args.max_steps:
            log.ev(kind="budget_exceeded", which="steps", steps=steps_taken, limit=args.max_steps)
            mark("failed", "budget_exceeded:steps")
            return 0

        # 1) drain control events
        code, ctr = http("GET", f"{base}/controls?task_id={args.task}&after_seq={last_seq}")
        if code == 200:
            for c in ctr.get("controls", []):
                last_seq = max(last_seq, c["seq"])
                if c.get("consumed_at"):
                    continue
                ack, _ = http("POST", f"{base}/controls/ack", {"seq": c["seq"], "by": owner})
                log.ev(kind="control_seen", ctype=c["type"], seq=c["seq"], latency_s=round(time.time() - c["ts"], 4))
                if c["type"] == "abort":
                    log.ev(kind="control_abort", seq=c["seq"])
                    # core already set status aborted
                    return 0
                if c["type"] == "pause":
                    log.ev(kind="control_pause", seq=c["seq"])
                    mark("paused", "paused by control event")
                    # wait for resume or abort
                    while True:
                        time.sleep(0.05)
                        code2, ctr2 = http("GET", f"{base}/controls?task_id={args.task}&after_seq={last_seq}")
                        if code2 != 200:
                            continue
                        for c2 in ctr2.get("controls", []):
                            last_seq = max(last_seq, c2["seq"])
                            if c2.get("consumed_at"):
                                continue
                            http("POST", f"{base}/controls/ack", {"seq": c2["seq"], "by": owner})
                            if c2["type"] == "abort":
                                log.ev(kind="control_abort", seq=c2["seq"], latency_s=round(time.time() - c2["ts"], 4))
                                return 0
                            if c2["type"] == "resume":
                                log.ev(kind="control_resume", seq=c2["seq"], latency_s=round(time.time() - c2["ts"], 4))
                                code3, r3 = http("GET", f"{base}/status?task_id={args.task}")
                                if code3 == 200:
                                    version = r3["version"]
                                mark("running", "resumed by control event")
                                break
                        else:
                            continue
                        break
                elif c["type"] in ("correct", "priority"):
                    log.ev(kind="control_note", ctype=c["type"], payload=c.get("payload"), seq=c["seq"])

        # 2) step execution (possible fault injection)
        step += 1
        steps_taken += 1
        t0 = time.time()
        if args.mode == "spin":
            # fixed CPU-bound work (not wall-clock bound) so a CPU quota changes wall time
            x = 0
            for _ in range(args.spin_iters):
                x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        elif args.mode == "crash" and step == args.crash_at:
            log.ev(kind="fault_crash", step=step)
            os._exit(137)
        elif args.mode == "hang":
            log.ev(kind="fault_hang", step=step)
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
            time.sleep(600)
        elif args.mode == "membomb":
            buf = bytearray(256 * 1024 * 1024)
            for i in range(0, len(buf), 4096):
                buf[i] = 1
            log.ev(kind="fault_membomb_allocated", step=step)
            time.sleep(0.2)
        elif args.mode == "provider_stall" and step == 2:
            # bounded retries against a hanging endpoint
            for attempt in range(1, args.max_retries + 1):
                a0 = time.time()
                c, rr = http("GET", args.provider_url, timeout=1.5)
                log.ev(kind="provider_attempt", attempt=attempt, code=c, dur_s=round(time.time() - a0, 3))
                if c != 0:
                    break
            if c == 0:
                log.ev(kind="budget_exceeded", which="provider_retries", retries=args.max_retries)
                mark("failed", "budget_exceeded:provider_retries")
                return 0
        else:
            time.sleep(args.step_sec)
        log.ev(kind="step_done", step=step, dur_s=round(time.time() - t0, 4))

        # 3) idempotent external action at one fixed step
        if step == 2 and args.mode != "crash" or (step == 2 and args.mode == "crash" and args.crash_at != 2):
            code, ar = http("POST", f"{base}/task/{args.task}/action",
                            {"idempotency_key": f"act:{args.task}:step2", "kind": "simulated_external"})
            log.ev(kind="action", step=step, code=code, duplicate=ar.get("duplicate"),
                   executed=ar.get("executed"), key=f"act:{args.task}:step2")
            if args.mode == "crash_after_action":
                log.ev(kind="fault_crash_after_action", step=step)
                os._exit(137)

        # 4) progress write with CAS (retry once on conflict after re-read)
        for _ in range(2):
            code, r = http("POST", f"{base}/task/{args.task}/progress",
                           {"expected_version": version, "step": f"step-{step}", "current": step,
                            "total": args.steps, "summary": f"running step {step}/{args.steps}"})
            if code == 200:
                version = r["version"]
                log.ev(kind="progress", step=step, version=version)
                break
            if code == 409:
                log.ev(kind="version_conflict", step=step, code=code, current_version=(r.get("current") or {}).get("version"))
                cur = r.get("current") or {}
                version = cur.get("version", version)
                if cur.get("status") == "aborted":
                    log.ev(kind="control_abort", source="status")
                    # acknowledge any pending control events (abort/pause/...) so none is lost
                    code2, ctr2 = http("GET", f"{base}/controls?task_id={args.task}&after_seq={last_seq}")
                    if code2 == 200:
                        for c2 in ctr2.get("controls", []):
                            if not c2.get("consumed_at"):
                                http("POST", f"{base}/controls/ack", {"seq": c2["seq"], "by": owner})
                    return 0
            else:
                log.ev(kind="progress_error", step=step, code=code, resp=r)

    # terminal done
    code, cur = http("GET", f"{base}/status?task_id={args.task}")
    if code == 200:
        version = cur.get("version", version)
    if cur.get("status") != "aborted":
        mark("done", f"completed {args.steps} steps")
    log.ev(kind="worker_done", steps=args.steps, wall_s=round(time.time() - started, 3))
    return 0


def _set_state(base, task, version, status, log):
    code, r = http("POST", f"{base}/task/{task}/state",
                   {"expected_version": version, "status": status, "summary": status})
    if code == 200:
        log.ev(kind="state", status=status, version=r["version"])
        return r["version"]
    log.ev(kind="state_conflict", status=status, code=code, resp=r)
    return None


if __name__ == "__main__":
    sys.exit(main())
