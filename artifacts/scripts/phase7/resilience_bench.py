#!/usr/bin/env python3
"""Phase 7 E7.3 bench: resource governance & resilience (budgets, conflicts, lost events,
crash recovery, duplicate execution)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import socket
import urllib.request
import urllib.error
from pathlib import Path

LAB = Path("<AOA_LAB_ROOT>")
HERE = LAB / "scripts/phase7"
PY = sys.executable
WORK = LAB / "work/phase7-res"
OUT = LAB / "results/phase7-resilience"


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


def wait_file(pf, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pf.exists() and pf.read_text().strip():
            return int(pf.read_text().strip())
        time.sleep(0.005)
    raise RuntimeError("port file not written")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start_core(d, db, pf, stale_after=10.0, port=0):
    pf = Path(pf)
    if pf.exists():
        pf.unlink()  # a stale port file from a killed instance must not be read as ready
    cmd = [PY, str(HERE / "interaction_core.py"), "--db", str(db), "--port-file", str(pf),
           "--stale-after", str(stale_after), "--port", str(port)]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(d / "core.err", "a"))
    real_port = wait_file(pf)
    return p, f"http://127.0.0.1:{real_port}"


def start_worker(d, url, task, extra, log_name="worker.jsonl"):
    log = d / log_name
    p = subprocess.Popen([PY, str(HERE / "worker.py"), "--core", url, "--task", task,
                          "--log", str(log)] + extra, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p, log


def read_log(p):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def scenario(name, fn):
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    t0 = time.time()
    try:
        res = fn(d)
        res["ok"] = True
    except Exception as e:
        import traceback
        res = {"ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-800:]}
    res["scenario"] = name
    res["wall_s"] = round(time.time() - t0, 2)
    print(f"[{name}] ok={res['ok']} {res.get('error','')}", flush=True)
    return res


def sc_budget_wall(d):
    db, pf = d / "s.db", d / "p"
    p, url = start_core(d, db, pf)
    t = time.time()
    w, log = start_worker(d, url, "T-bw", ["--steps", "20", "--step-sec", "0.2", "--budget-sec", "0.9",
                                           "--owner", "bw"])
    rc = w.wait(timeout=20)
    wall = time.time() - t
    _, st = http("GET", url + "/status?task_id=T-bw")
    p.terminate(); p.wait(timeout=5)
    return {"worker_rc": rc, "wall_s": round(wall, 2), "final_status": st.get("status"),
            "summary": st.get("summary"), "progress": st.get("progress_current"),
            "stopped_near_budget": 0.7 <= wall <= 1.6 and st.get("status") == "failed"}


def sc_budget_steps(d):
    db, pf = d / "s.db", d / "p"
    p, url = start_core(d, db, pf)
    w, log = start_worker(d, url, "T-bs", ["--steps", "10", "--step-sec", "0.05", "--max-steps", "3",
                                           "--owner", "bs"])
    rc = w.wait(timeout=20)
    _, st = http("GET", url + "/status?task_id=T-bs")
    p.terminate(); p.wait(timeout=5)
    return {"worker_rc": rc, "final_status": st.get("status"), "summary": st.get("summary"),
            "progress": st.get("progress_current"), "capped_at_3": st.get("progress_current") == 3}


def sc_version_conflict(d):
    db, pf = d / "s.db", d / "p"
    p, url = start_core(d, db, pf)
    http("POST", url + "/task", {"task_id": "T-vc", "total_steps": 5})
    results = []
    lock = threading.Lock()
    def writer(step):
        code, r = http("POST", url + "/task/T-vc/progress",
                       {"expected_version": 1, "step": f"step-{step}", "current": step, "total": 5})
        with lock:
            results.append({"step": step, "code": code})
    ts = [threading.Thread(target=writer, args=(i,)) for i in (1, 2)]
    for t in ts: t.start()
    for t in ts: t.join()
    _, st = http("GET", url + "/status?task_id=T-vc")
    _, evs = http("GET", url + "/events?task_id=T-vc&after_seq=0")
    progress_events = [e for e in evs.get("events", []) if e.get("type") == "progress"]
    p.terminate(); p.wait(timeout=5)
    return {"results": results, "codes": sorted(r["code"] for r in results),
            "one_winner_one_conflict": sorted(r["code"] for r in results) == [200, 409],
            "final_version": st.get("version"), "progress_events": len(progress_events)}


def sc_stale_control(d):
    db, pf = d / "s.db", d / "p"
    p, url = start_core(d, db, pf)
    http("POST", url + "/task", {"task_id": "T-sc", "total_steps": 5})
    http("POST", url + "/task/T-sc/progress", {"expected_version": 1, "step": "s1", "current": 1, "total": 5})
    http("POST", url + "/task/T-sc/progress", {"expected_version": 2, "step": "s2", "current": 2, "total": 5})
    code, r = http("POST", url + "/control", {"task_id": "T-sc", "type": "abort", "expected_version": 2})
    _, ctr = http("GET", url + "/controls?task_id=T-sc&after_seq=0")
    p.terminate(); p.wait(timeout=5)
    return {"control_code": code, "resp": r, "rejected_stale": code == 409 and r.get("error") == "stale_control",
            "stored_controls": len(ctr.get("controls", []))}


def sc_duplicate_worker(d):
    db, pf = d / "s.db", d / "p"
    p, url = start_core(d, db, pf)
    w1, l1 = start_worker(d, url, "T-dup", ["--steps", "10", "--step-sec", "0.25", "--owner", "owner-A"],
                          "worker-A.jsonl")
    time.sleep(0.3)
    w2, l2 = start_worker(d, url, "T-dup", ["--steps", "10", "--step-sec", "0.25", "--owner", "owner-B",
                                            "--resume"], "worker-B.jsonl")
    try:
        rc2 = w2.wait(timeout=10)
    except subprocess.TimeoutExpired:
        w2.kill(); rc2 = "timeout"
    rc1 = w1.wait(timeout=30)
    _, st = http("GET", url + "/status?task_id=T-dup")
    rows2 = read_log(l2)
    p.terminate(); p.wait(timeout=5)
    return {"workerA_rc": rc1, "workerB_rc": rc2, "workerB_refused": rc2 == 3,
            "workerB_claim_refused": any(r.get("kind") == "claim_refused" for r in rows2),
            "final_status": st.get("status"), "final_step": st.get("progress_current")}


def sc_lost_event_core_kill(d):
    db, pf = d / "s.db", d / "p"
    port = free_port()
    p, url = start_core(d, db, pf, stale_after=10.0, port=port)
    w, log = start_worker(d, url, "T-lost", ["--steps", "8", "--step-sec", "0.8", "--owner", "lost"])
    time.sleep(0.35)
    code_c, rc_ctl = http("POST", url + "/control", {"task_id": "T-lost", "type": "correct",
                                                     "payload": {"note": "keep me"}})
    # kill the core hard right after accepting the control event
    os.kill(p.pid, signal.SIGKILL)
    p.wait(timeout=5)
    time.sleep(0.15)
    p2, url2 = start_core(d, db, pf, stale_after=10.0, port=port)
    rc = w.wait(timeout=40)
    time.sleep(0.2)
    _, ctr = http("GET", url2 + "/controls?task_id=T-lost&after_seq=0")
    _, st = http("GET", url2 + "/status?task_id=T-lost")
    rows = read_log(log)
    seen = [r for r in rows if r.get("kind") == "control_seen" and r.get("ctype") == "correct"]
    con = sqlite3.connect(db)
    integ = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    p2.terminate(); p2.wait(timeout=5)
    return {"control_post_code": code_c, "worker_rc": rc, "final_status": st.get("status"),
            "controls_stored": len(ctr.get("controls", [])),
            "consumed": sum(1 for c in ctr.get("controls", []) if c.get("consumed_at")),
            "worker_saw_correct_exactly_once": len(seen) == 1,
            "integrity_check": integ}


def sc_core_crash_loop(d):
    db, pf = d / "s.db", d / "p"
    port = free_port()
    p, url = start_core(d, db, pf, port=port)
    rounds = []
    for i in range(3):
        w, log = start_worker(d, url, f"T-cl-{i}", ["--steps", "6", "--step-sec", "0.15", "--owner", f"o{i}"],
                              f"worker-{i}.jsonl")
        time.sleep(0.25)
        os.kill(p.pid, signal.SIGKILL)
        p.wait(timeout=5)
        time.sleep(0.1)
        p, url = start_core(d, db, pf, port=port)
        rc = w.wait(timeout=30)
        _, st = http("GET", url + f"/status?task_id=T-cl-{i}")
        rounds.append({"i": i, "worker_rc": rc, "status": st.get("status"),
                       "step": st.get("progress_current")})
    con = sqlite3.connect(db)
    integ = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    p.terminate(); p.wait(timeout=5)
    return {"rounds": rounds, "all_done": all(r["status"] == "done" and r["step"] == 6 for r in rounds),
            "integrity_check": integ}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    r = {
        "budget_wall": scenario("budget_wall", sc_budget_wall),
        "budget_steps": scenario("budget_steps", sc_budget_steps),
        "version_conflict": scenario("version_conflict", sc_version_conflict),
        "stale_control": scenario("stale_control", sc_stale_control),
        "duplicate_worker": scenario("duplicate_worker", sc_duplicate_worker),
        "lost_event_core_kill": scenario("lost_event_core_kill", sc_lost_event_core_kill),
        "core_crash_loop": scenario("core_crash_loop", sc_core_crash_loop),
    }
    (OUT / "results.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    print(json.dumps(r, indent=1, ensure_ascii=False)[:3500])


if __name__ == "__main__":
    main()
