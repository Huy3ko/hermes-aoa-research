#!/usr/bin/env python3
"""Phase 7 E7.1 bench: interaction independence (blocked session vs separate core).

Measures time-to-first-meaningful-answer for deterministic status queries while a worker
runs; cold (fresh core) and warm (running core) separated. Validates every answer against
the persisted state (status truth) and runs negative tests (unknown task / worker-only info).
Also measures typed control delivery (correct/pause/resume/abort).
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

LAB = Path("<AOA_LAB_ROOT>")
HERE = LAB / "scripts/phase7"
PY = sys.executable
WORK = LAB / "work/phase7-int"
OUT = LAB / "results/phase7-interaction"
STEPS = 5
STEP_SEC = 0.4
N_REPEAT = 6


def http(method, url, body=None, timeout=5.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode() or "{}")


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[i], 3)


def wait_file(pf: Path, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pf.exists() and pf.read_text().strip():
            return int(pf.read_text().strip()), t0
        time.sleep(0.005)
    raise RuntimeError(f"port file {pf} not written")


def base_url(port):
    return f"http://127.0.0.1:{port}"


def proc_cpu_rss(pid):
    try:
        st = Path(f"/proc/{pid}/stat").read_text().split()
        utime, stime = int(st[13]), int(st[14])
        ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        rss_kb = None
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss_kb = int(line.split()[1])
        return {"cpu_s": round((utime + stime) / ticks, 3), "vmrss_kb": rss_kb}
    except Exception:
        return {"cpu_s": None, "vmrss_kb": None}


def run_separate(idx):
    d = WORK / f"sep-{idx}"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    db = d / "state.db"
    pf = d / "core.port"
    wlog = d / "worker.jsonl"
    # pre-seed schema + task so the cold query gets a meaningful answer
    sys.path.insert(0, str(HERE))
    from interaction_core import Store  # local lab module only
    st = Store(str(db))
    st.conn.execute("INSERT INTO tasks(task_id,version,status,step,progress_current,progress_total,summary,owner,created_at,updated_at) "
                    "VALUES('T-sep',1,'running','init',0,?, '', NULL, ?, ?)",
                    (STEPS, time.time(), time.time()))
    st.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES('T-sep',?,?,?,?,?)",
                    (time.time(), "state", "created", 1, json.dumps({"total": STEPS})))
    st.conn.close()

    t_spawn = time.time()
    core = subprocess.Popen([PY, str(HERE / "interaction_core.py"), "--db", str(db), "--port-file", str(pf)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port, _ = wait_file(pf)
    u = base_url(port)
    # cold: first meaningful /status answer right after spawn
    t0 = time.time()
    while True:
        try:
            _, r = http("GET", u + "/status?task_id=T-sep", timeout=2)
            if r.get("known") and r.get("version", 0) >= 1:
                break
        except Exception:
            pass
        time.sleep(0.002)
    cold_status_ms = (time.time() - t_spawn) * 1000.0
    cold_first_query_ms = (time.time() - t0) * 1000.0
    health_pid = r  # not used

    worker = subprocess.Popen([PY, str(HERE / "worker.py"), "--core", u, "--task", "T-sep",
                               "--steps", str(STEPS), "--step-sec", str(STEP_SEC),
                               "--log", str(wlog), "--resume", "--owner", f"sep-{idx}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    warm = []
    answers = []
    t_start = time.time()
    while time.time() - t_start < STEPS * STEP_SEC + 1.5:
        if worker.poll() is not None and time.time() - t_start > 0.6:
            # keep polling a little after exit to catch final state, then stop
            pass
        q0 = time.time()
        try:
            _, r = http("GET", u + "/status?task_id=T-sep", timeout=2)
            dt = (time.time() - q0) * 1000.0
            warm.append(dt)
            answers.append({"ms": round(dt, 3), "version": r.get("version"), "step": r.get("step"),
                            "status": r.get("status"), "progress": r.get("progress_current"),
                            "answer": r.get("answer")})
        except Exception as e:
            answers.append({"ms": None, "error": str(e)})
        time.sleep(0.02)
    worker.wait(timeout=15)
    _, final = http("GET", u + "/status?task_id=T-sep")
    # status truth: every reported (version, step) must match the authoritative event log
    truth_ok, truth_checked = True, 0
    _, evs = http("GET", u + f"/events?task_id=T-sep&after_seq=0")
    vmap = {}
    cur_step, cur_prog, cur_status = "init", 0, "queued"
    for e in evs.get("events", []):
        try:
            pl = json.loads(e.get("payload") or "{}")
        except Exception:
            pl = {}
        if e.get("kind") == "state" and e.get("type") == "progress":
            cur_step = pl.get("step", cur_step)
            cur_prog = pl.get("current", cur_prog)
            cur_status = "running"
        elif e.get("kind") == "state" and e.get("type") == "terminal":
            cur_status = pl.get("status", cur_status)
        elif e.get("kind") == "state" and e.get("type") == "created":
            cur_status = "queued"
        elif e.get("kind") == "state" and e.get("type") == "abort_requested":
            cur_status = "aborted"
        if e.get("version") is not None:
            vmap[e["version"]] = (cur_step, cur_prog, cur_status)
    mism = []
    for a in answers:
        if a.get("version") in vmap:
            truth_checked += 1
            exp_step, exp_prog, _ = vmap[a["version"]]
            if a.get("step") != exp_step or a.get("progress") != exp_prog:
                truth_ok = False
                if len(mism) < 5:
                    mism.append({"answer": a, "expected": [exp_step, exp_prog]})
    # monotonic version
    vers = [a["version"] for a in answers if a.get("version")]
    monotonic = all(vers[i] <= vers[i + 1] for i in range(len(vers) - 1))
    # negative tests
    _, neg_unknown = http("GET", u + "/status?task_id=T-does-not-exist")
    _, neg_worker_only = http("GET", u + "/ask?task_id=T-sep&topic=current_file")
    neg_ok = (neg_unknown.get("known") is False and neg_worker_only.get("known") is False
              and "nicht im gemeinsamen Zustand" in neg_worker_only.get("answer", ""))
    log_rows = [json.loads(x) for x in wlog.read_text().splitlines() if x.strip()]
    cpu = proc_cpu_rss(core.pid)
    core.terminate()
    try:
        core.wait(timeout=5)
    except subprocess.TimeoutExpired:
        core.kill()
    return {
        "arm": "separate_core", "idx": idx,
        "cold_status_ms": round(cold_status_ms, 3),
        "cold_after_ready_ms": round(cold_first_query_ms, 3),
        "warm_ms": [round(x, 3) for x in warm],
        "warm_p50_ms": pct(warm, 50), "warm_p95_ms": pct(warm, 95), "warm_max_ms": max(warm or [0]),
        "n_queries": len(warm),
        "final_status": final.get("status"), "final_step": final.get("progress_current"),
        "truth_checked": truth_checked, "truth_ok": truth_ok, "truth_mismatches": mism, "monotonic_version": monotonic,
        "negative_tests_ok": bool(neg_ok),
        "neg_unknown": neg_unknown.get("answer"), "neg_worker_only": neg_worker_only.get("answer"),
        "core_overhead": cpu,
        "worker_wall_s": round(log_rows[-1]["ts"] - log_rows[0]["ts"], 3) if log_rows else None,
    }


def run_blocked(idx):
    d = WORK / f"blk-{idx}"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    pf = d / "srv.port"
    t_spawn = time.time()
    srv = subprocess.Popen([PY, str(HERE / "blocked_worker_server.py"), "--port-file", str(pf),
                            "--steps", str(STEPS), "--step-sec", str(STEP_SEC)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port, _ = wait_file(pf)
    u = base_url(port)
    # cold: first status answer (must wait for the running step to release the lock)
    t0 = time.time()
    _, r = http("GET", u + "/status", timeout=10)
    cold_ms = (time.time() - t_spawn) * 1000.0
    lats = []
    answers = []
    t_start = time.time()
    while time.time() - t_start < STEPS * STEP_SEC + 1.0:
        q0 = time.time()
        try:
            _, r = http("GET", u + "/status", timeout=10)
            dt = (time.time() - q0) * 1000.0
            lats.append(dt)
            answers.append({"ms": round(dt, 3), "step": r.get("step"), "version": r.get("version"),
                            "status": r.get("status")})
        except Exception as e:
            answers.append({"ms": None, "error": str(e)})
        if r.get("status") == "done":
            break
        time.sleep(0.02)
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except subprocess.TimeoutExpired:
        srv.kill()
    return {
        "arm": "blocked_session", "idx": idx,
        "cold_status_ms": round(cold_ms, 3),
        "warm_ms": [round(x, 3) for x in lats],
        "warm_p50_ms": pct(lats, 50), "warm_p95_ms": pct(lats, 95), "warm_max_ms": max(lats or [0]),
        "n_queries": len(lats),
    }


def control_test():
    """Typed control events: correct/pause/resume/abort delivery latency."""
    d = WORK / "ctrl"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    db, pf, wlog = d / "state.db", d / "core.port", d / "worker.jsonl"
    core = subprocess.Popen([PY, str(HERE / "interaction_core.py"), "--db", str(db), "--port-file", str(pf)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port, _ = wait_file(pf)
    u = base_url(port)
    w = subprocess.Popen([PY, str(HERE / "worker.py"), "--core", u, "--task", "T-ctrl",
                          "--steps", "30", "--step-sec", "0.2", "--log", str(wlog), "--owner", "ctrl-owner"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.35)
    t = time.time()
    _, rc = http("POST", u + "/control", {"task_id": "T-ctrl", "type": "correct",
                                          "payload": {"note": "use source B"}})
    correct_post = t
    time.sleep(0.25)
    t = time.time()
    _, rp = http("POST", u + "/control", {"task_id": "T-ctrl", "type": "pause"})
    pause_post = t
    time.sleep(0.6)
    _, rq = http("GET", u + "/status?task_id=T-ctrl")
    paused_state = rq.get("status")
    t = time.time()
    http("POST", u + "/control", {"task_id": "T-ctrl", "type": "resume"})
    resume_post = t
    time.sleep(0.5)
    t = time.time()
    http("POST", u + "/control", {"task_id": "T-ctrl", "type": "abort"})
    abort_post = t
    try:
        w.wait(timeout=5)
    except subprocess.TimeoutExpired:
        w.kill()
    abort_exit_s = time.time() - abort_post
    _, final = http("GET", u + "/status?task_id=T-ctrl")
    _, ctrls = http("GET", u + "/controls?task_id=T-ctrl&after_seq=0")
    core.terminate()
    try:
        core.wait(timeout=5)
    except subprocess.TimeoutExpired:
        core.kill()
    rows = [json.loads(x) for x in wlog.read_text().splitlines() if x.strip()]
    def first_lat(ctype):
        for e in rows:
            if e.get("kind") == "control_seen" and e.get("ctype") == ctype:
                return e.get("latency_s")
            if ctype == "resume" and e.get("kind") == "control_resume":
                return e.get("latency_s")
        return None
    return {
        "correct_seen_latency_s": first_lat("correct"),
        "pause_seen_latency_s": first_lat("pause"),
        "paused_state": paused_state,
        "resume_seen_latency_s": first_lat("resume"),
        "abort_to_worker_exit_s": round(abort_exit_s, 3),
        "final_status": final.get("status"),
        "controls": [{"seq": c["seq"], "type": c["type"], "consumed_at": c["consumed_at"]} for c in ctrls.get("controls", [])],
        "all_consumed": all(c["consumed_at"] is not None for c in ctrls.get("controls", [])),
        "worker_exit_code": w.returncode,
    }


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    sep = [run_separate(i) for i in range(N_REPEAT)]
    blk = [run_blocked(i) for i in range(N_REPEAT)]
    ctrl = control_test()
    all_sep_warm = [x for r in sep for x in r["warm_ms"]]
    all_blk_warm = [x for r in blk for x in r["warm_ms"]]
    summary = {
        "n_repeat": N_REPEAT, "steps": STEPS, "step_sec": STEP_SEC,
        "separate_core": {
            "cold_status_ms": {"p50": pct([r["cold_status_ms"] for r in sep], 50),
                               "p95": pct([r["cold_status_ms"] for r in sep], 95),
                               "values": [r["cold_status_ms"] for r in sep]},
            "warm_ms": {"n": len(all_sep_warm), "p50": pct(all_sep_warm, 50),
                        "p95": pct(all_sep_warm, 95), "max": round(max(all_sep_warm), 3)},
            "truth_ok_all": all(r["truth_ok"] for r in sep),
            "truth_checks": sum(r["truth_checked"] for r in sep),
            "monotonic_all": all(r["monotonic_version"] for r in sep),
            "negative_tests_ok_all": all(r["negative_tests_ok"] for r in sep),
            "final_done_all": all(r["final_status"] == "done" and r["final_step"] == STEPS for r in sep),
            "core_rss_kb": statistics.median([r["core_overhead"]["vmrss_kb"] for r in sep if r["core_overhead"]["vmrss_kb"]]),
            "core_cpu_s": statistics.median([r["core_overhead"]["cpu_s"] for r in sep if r["core_overhead"]["cpu_s"] is not None]),
        },
        "blocked_session": {
            "cold_status_ms": {"p50": pct([r["cold_status_ms"] for r in blk], 50),
                               "p95": pct([r["cold_status_ms"] for r in blk], 95),
                               "values": [r["cold_status_ms"] for r in blk]},
            "warm_ms": {"n": len(all_blk_warm), "p50": pct(all_blk_warm, 50),
                        "p95": pct(all_blk_warm, 95), "max": round(max(all_blk_warm), 3)},
        },
        "control_events": ctrl,
        "runs": {"separate": sep, "blocked": blk},
    }
    (OUT / "results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps({k: summary[k] for k in ("separate_core", "blocked_session", "control_events")},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
