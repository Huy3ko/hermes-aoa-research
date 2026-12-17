#!/usr/bin/env python3
"""Phase 7 E7.2 bench: protected core & fault isolation (separate processes, cgroup limits)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LAB = Path("<AOA_LAB_ROOT>")
HERE = LAB / "scripts/phase7"
PY = sys.executable
WORK = LAB / "work/phase7-fault"
OUT = LAB / "results/phase7-faults"


def http(method, url, body=None, timeout=3.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[i], 3)


def wait_file(pf, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pf.exists() and pf.read_text().strip():
            return int(pf.read_text().strip())
        time.sleep(0.005)
    raise RuntimeError("port file not written")


def proc_stats(pid):
    try:
        st = Path(f"/proc/{pid}/stat").read_text().split()
        utime, stime = int(st[13]), int(st[14])
        ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        rss = None
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss = int(line.split()[1])
        return {"cpu_s": round((utime + stime) / ticks, 3), "vmrss_kb": rss}
    except Exception:
        return {"cpu_s": None, "vmrss_kb": None}


def cg_prefix(props):
    if not props:
        return []
    cmd = ["systemd-run", "--user", "--quiet", "--scope", "--collect"]
    for k, v in props.items():
        cmd += ["-p", f"{k}={v}"]
    return cmd + ["--"]


def start_core(d, stale_after=1.0, limits=True):
    d.mkdir(parents=True, exist_ok=True)
    db, pf, err = d / "state.db", d / "core.port", d / "core.err"
    props = {"MemoryMax": "96M", "CPUQuota": "100%", "TasksMax": "64"} if limits else {}
    cmd = cg_prefix(props) + [PY, str(HERE / "interaction_core.py"), "--db", str(db),
                              "--port-file", str(pf), "--stale-after", str(stale_after)]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(err, "w"))
    port = wait_file(pf)
    return {"proc": p, "port": port, "url": f"http://127.0.0.1:{port}", "db": db, "dir": d}


def start_worker(d, url, task, extra, cg=None):
    log = d / f"worker-{len(list(d.glob('worker-*.jsonl'))) + 1}.jsonl"
    cmd = cg_prefix(cg) + [PY, str(HERE / "worker.py"), "--core", url, "--task", task,
                           "--log", str(log)] + extra
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p, log


def poll_status(url, task, stop, interval=0.05):
    lats, fails, stale_flags = [], 0, 0
    while not stop.is_set():
        q = time.time()
        code, r = http("GET", f"{url}/status?task_id={task}", timeout=1.0)
        dt = (time.time() - q) * 1000.0
        if code == 200:
            lats.append(dt)
            if r.get("stale"):
                stale_flags += 1
        else:
            fails += 1
        time.sleep(interval)
    return {"n": len(lats), "p50_ms": pct(lats, 50), "p95_ms": pct(lats, 95),
            "max_ms": round(max(lats), 3) if lats else None, "failures": fails,
            "stale_observed": stale_flags}


def stop_core(c):
    try:
        c["proc"].terminate()
        c["proc"].wait(timeout=5)
    except Exception:
        try:
            c["proc"].kill()
        except Exception:
            pass


def scenario(name, fn):
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    t0 = time.time()
    try:
        res = fn(d)
        res["scenario"] = name
        res["ok"] = True
    except Exception as e:
        import traceback
        res = {"scenario": name, "ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-800:]}
    res["wall_s"] = round(time.time() - t0, 2)
    print(f"[{name}] ok={res['ok']} {res.get('error','')}", flush=True)
    return res


def sc_normal(d):
    c = start_core(d)
    stop = threading.Event()
    th = threading.Thread(target=lambda: None)
    out = {}
    def poll():
        out.update(poll_status(c["url"], "T-norm", stop, 0.05))
    t = threading.Thread(target=poll); t.start()
    w, log = start_worker(d, c["url"], "T-norm", ["--steps", "6", "--step-sec", "0.2", "--owner", "w-norm"],
                          {"MemoryMax": "64M", "MemorySwapMax": "0", "CPUQuota": "50%", "TasksMax": "32"})
    rc = w.wait(timeout=30)
    time.sleep(0.2)
    stop.set(); t.join()
    _, final = http("GET", c["url"] + "/status?task_id=T-norm")
    stats = proc_stats(c["proc"].pid)
    core_alive = c["proc"].poll() is None
    stop_core(c)
    return {"core_alive": core_alive, "core_status": final.get("status"), "final_step": final.get("progress_current"),
            "worker_rc": rc, "latency": out, "core": stats}


def sc_sigkill_resume(d):
    c = start_core(d, stale_after=0.8)
    w, log1 = start_worker(d, c["url"], "T-kill", ["--steps", "12", "--step-sec", "0.15", "--owner", "w-kill"],
                           {"MemoryMax": "64M", "MemorySwapMax": "0", "CPUQuota": "50%"})
    time.sleep(0.55)
    os.kill(w.pid, signal.SIGKILL) if False else None  # --scope child pid == p.pid; verify below
    # kill the process group of the worker (systemd-run scope passes signal through)
    try:
        os.kill(w.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        w.wait(timeout=5)
    except Exception:
        pass
    time.sleep(0.15)
    _, st_killed = http("GET", c["url"] + "/status?task_id=T-kill")
    time.sleep(1.0)
    _, st_stale = http("GET", c["url"] + "/status?task_id=T-kill")
    core_alive = c["proc"].poll() is None
    w2, log2 = start_worker(d, c["url"], "T-kill", ["--steps", "12", "--step-sec", "0.15",
                                                    "--owner", "w-kill-2", "--resume"],
                            {"MemoryMax": "64M", "MemorySwapMax": "0", "CPUQuota": "50%"})
    rc2 = w2.wait(timeout=30)
    _, final = http("GET", c["url"] + "/status?task_id=T-kill")
    def steps(path):
        return [json.loads(x)["step"] for x in path.read_text().splitlines()
                if x.strip() and json.loads(x).get("kind") == "progress"]
    s1, s2 = steps(log1), steps(log2)
    allsteps = s1 + s2
    stop_core(c)
    return {"core_alive": core_alive, "status_after_kill": st_killed.get("status"),
            "progress_after_kill": st_killed.get("progress_current"),
            "stale_after_1s": st_stale.get("stale"),
            "resume_rc": rc2, "final_status": final.get("status"), "final_step": final.get("progress_current"),
            "steps_run1": s1, "steps_run2": s2,
            "unique_steps_no_duplicate_progress": sorted(allsteps) == list(range(1, 13))
            and len(allsteps) == len(set(allsteps))}


def sc_crash_after_action(d):
    c = start_core(d)
    w1, log1 = start_worker(d, c["url"], "T-act", ["--steps", "5", "--step-sec", "0.15",
                                                   "--mode", "crash_after_action", "--owner", "a1"],
                            {"MemoryMax": "64M", "MemorySwapMax": "0"})
    rc1 = w1.wait(timeout=20)
    _, st1 = http("GET", c["url"] + "/status?task_id=T-act")
    _, acts1 = http("GET", c["url"] + "/actions?task_id=T-act")
    w2, log2 = start_worker(d, c["url"], "T-act", ["--steps", "5", "--step-sec", "0.15",
                                                   "--owner", "a1", "--resume"],
                            {"MemoryMax": "64M", "MemorySwapMax": "0"})
    rc2 = w2.wait(timeout=20)
    _, final = http("GET", c["url"] + "/status?task_id=T-act")
    _, acts2 = http("GET", c["url"] + "/actions?task_id=T-act")
    rows = [json.loads(x) for x in log2.read_text().splitlines() if x.strip()]
    dup_seen = any(r.get("kind") == "action" and r.get("duplicate") is True for r in rows)
    stop_core(c)
    return {"run1_rc": rc1, "status_after_crash": st1.get("status"), "progress_after_crash": st1.get("progress_current"),
            "actions_after_crash": acts1.get("count"), "run2_rc": rc2,
            "final_status": final.get("status"), "final_step": final.get("progress_current"),
            "actions_final": acts2.get("count"), "duplicate_avoided": dup_seen and acts2.get("count") == 1}


def sc_hang_stale_abort(d):
    c = start_core(d, stale_after=0.6)
    w, log = start_worker(d, c["url"], "T-hang", ["--steps", "5", "--step-sec", "0.2",
                                                 "--mode", "hang", "--owner", "h1"],
                          {"MemoryMax": "64M", "MemorySwapMax": "0"})
    time.sleep(1.0)
    _, stale = http("GET", c["url"] + "/status?task_id=T-hang")
    alive_before = c["proc"].poll() is None
    t_abort = time.time()
    code, r = http("POST", c["url"] + "/control", {"task_id": "T-hang", "type": "abort"})
    time.sleep(0.3)
    worker_alive_after_abort = w.poll() is None
    _, st_abort = http("GET", c["url"] + "/status?task_id=T-hang")
    if worker_alive_after_abort:
        w.kill(); w.wait(timeout=5)
    stop_core(c)
    return {"core_alive": alive_before, "stale_flagged": stale.get("stale"), "stale_answer": stale.get("answer"),
            "abort_accepted": code == 201, "status_after_abort": st_abort.get("status"),
            "worker_alive_after_abort_0_3s": worker_alive_after_abort,
            "cooperative_abort_insufficient_for_hung_process": worker_alive_after_abort}


def sc_spin(d, quota):
    c = start_core(d)
    stop = threading.Event()
    out = {}
    def poll():
        out.update(poll_status(c["url"], "T-spin", stop, 0.05))
    t = threading.Thread(target=poll); t.start()
    cg = {"MemoryMax": "64M", "MemorySwapMax": "0"}
    if quota:
        cg["CPUQuota"] = quota
    w, log = start_worker(d, c["url"], "T-spin", ["--steps", "4", "--step-sec", "0.3", "--mode", "spin",
                                                  "--owner", f"sp-{quota}"], cg)
    t0 = time.time()
    rc = w.wait(timeout=40)
    wall = time.time() - t0
    time.sleep(0.2)
    stop.set(); t.join()
    stats = proc_stats(c["proc"].pid)
    stop_core(c)
    return {"quota": quota, "worker_rc": rc, "worker_wall_s": round(wall, 2),
            "core": stats, "latency": out}


def sc_membomb(d):
    c = start_core(d)
    stop = threading.Event()
    out = {}
    def poll():
        out.update(poll_status(c["url"], "T-mem", stop, 0.05))
    t = threading.Thread(target=poll); t.start()
    w, log = start_worker(d, c["url"], "T-mem", ["--steps", "5", "--step-sec", "0.2", "--mode", "membomb",
                                                 "--owner", "mem"], {"MemoryMax": "48M", "MemorySwapMax": "0"})
    try:
        rc = w.wait(timeout=20)
    except subprocess.TimeoutExpired:
        w.kill(); rc = "timeout"
    time.sleep(0.3)
    stop.set(); t.join()
    core_alive = c["proc"].poll() is None
    _, st = http("GET", c["url"] + "/status?task_id=T-mem")
    stop_core(c)
    return {"worker_rc": rc, "core_alive": core_alive, "task_status": st.get("status"),
            "latency": out}


def sc_overload(d):
    c = start_core(d)
    workers = []
    for i in range(6):
        w, log = start_worker(d, c["url"], f"T-ov-{i}", ["--steps", "3", "--step-sec", "0.8", "--mode", "spin",
                                                         "--owner", f"ov-{i}"],
                              {"MemoryMax": "48M", "MemorySwapMax": "0", "CPUQuota": "50%", "TasksMax": "16"})
        workers.append(w)
    time.sleep(0.3)
    out = poll_status(c["url"], "T-ov-0", threading.Event(), 0.05) if False else None
    stop = threading.Event()
    res = {}
    def poll():
        res.update(poll_status(c["url"], "T-ov-0", stop, 0.05))
    t = threading.Thread(target=poll); t.start()
    time.sleep(2.5)
    stop.set(); t.join()
    for w in workers:
        try:
            w.wait(timeout=15)
        except Exception:
            w.kill()
    stats = proc_stats(c["proc"].pid)
    core_alive = c["proc"].poll() is None
    stop_core(c)
    return {"core_alive": core_alive, "core": stats, "latency_under_load": res, "n_workers": len(workers)}


class _StallH(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, format, *a):
        return
    def do_GET(self):
        time.sleep(20)  # hangs


def sc_provider_stall(d):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _StallH)
    srv.daemon_threads = True
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    c = start_core(d)
    w, log = start_worker(d, c["url"], "T-prov", ["--steps", "4", "--step-sec", "0.1",
                                                  "--mode", "provider_stall",
                                                  "--provider-url", f"http://127.0.0.1:{port}/v1/chat",
                                                  "--max-retries", "2", "--owner", "prov"],
                          {"MemoryMax": "64M", "MemorySwapMax": "0"})
    t0 = time.time()
    rc = w.wait(timeout=30)
    wall = time.time() - t0
    _, st = http("GET", c["url"] + "/status?task_id=T-prov")
    attempts = [json.loads(x) for x in log.read_text().splitlines() if '"provider_attempt"' in x]
    srv.shutdown()
    stop_core(c)
    return {"worker_rc": rc, "wall_s": round(wall, 2), "attempts": len(attempts),
            "attempt_codes": [a.get("code") for a in attempts],
            "attempt_durs": [a.get("dur_s") for a in attempts],
            "final_status": st.get("status"), "summary": st.get("summary"),
            "bounded_not_hung": wall < 8 and len(attempts) == 2}


def plugin_faults():
    d = WORK / "plugin"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    res = {}
    # 1) unguarded main-thread hook: host dies at startup
    pf1 = d / "p1.port"
    p1 = subprocess.Popen([PY, str(HERE / "plugin_fault_host.py"), "--mode", "unguarded_main",
                           "--port-file", str(pf1)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    out1, err1 = p1.communicate(timeout=10)
    res["unguarded_main"] = {"exit_code": p1.returncode,
                             "server_started": pf1.exists(),
                             "error_tail": (err1 or "")[-160:].strip()}
    # 2) unguarded request thread hook: request fails, host stays
    pf2 = d / "p2.port"
    p2 = subprocess.Popen([PY, str(HERE / "plugin_fault_host.py"), "--mode", "unguarded_request",
                           "--port-file", str(pf2)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port2 = wait_file(pf2)
    code2, r2 = http("GET", f"http://127.0.0.1:{port2}/status")
    h2, _ = http("GET", f"http://127.0.0.1:{port2}/health")
    p2.terminate(); p2.wait(timeout=5)
    res["unguarded_request"] = {"status_code": code2, "resp": r2, "health_after": h2}
    # 3) guarded in-process hook: fail-open, degraded flag
    pf3 = d / "p3.port"
    p3 = subprocess.Popen([PY, str(HERE / "plugin_fault_host.py"), "--mode", "guarded_request",
                           "--port-file", str(pf3)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port3 = wait_file(pf3)
    code3, r3 = http("GET", f"http://127.0.0.1:{port3}/status")
    p3.terminate(); p3.wait(timeout=5)
    res["guarded_request"] = {"status_code": code3, "resp": r3}
    # 4) isolated extension process: crash leaves host healthy and disables the extension
    pf4 = d / "p4.port"
    p4 = subprocess.Popen([PY, str(HERE / "plugin_fault_host.py"), "--mode", "isolated_ext",
                           "--port-file", str(pf4), "--ext-script", str(HERE / "faulty_extension.py")],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port4 = wait_file(pf4)
    time.sleep(0.5)
    code4, r4 = http("GET", f"http://127.0.0.1:{port4}/status")
    h4, hr4 = http("GET", f"http://127.0.0.1:{port4}/health")
    p4.terminate(); p4.wait(timeout=5)
    res["isolated_ext"] = {"status_code": code4, "resp": r4, "health": hr4}
    return res


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    r = {}
    r["normal"] = scenario("normal", sc_normal)
    r["sigkill_resume"] = scenario("sigkill_resume", sc_sigkill_resume)
    r["crash_after_action"] = scenario("crash_after_action", sc_crash_after_action)
    r["hang_stale_abort"] = scenario("hang_stale_abort", sc_hang_stale_abort)
    r["spin_limited"] = scenario("spin_limited", lambda d: sc_spin(d, "25%"))
    r["spin_unlimited_cpu"] = scenario("spin_unlimited_cpu", lambda d: sc_spin(d, None))
    r["membomb"] = scenario("membomb", sc_membomb)
    r["overload"] = scenario("overload", sc_overload)
    r["provider_stall"] = scenario("provider_stall", sc_provider_stall)
    r["plugin_faults"] = plugin_faults()
    (OUT / "results.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    print(json.dumps({k: v for k, v in r.items() if k != "plugin_faults"}, indent=1, ensure_ascii=False)[:3000])
    print("plugin:", json.dumps(r["plugin_faults"], ensure_ascii=False))


if __name__ == "__main__":
    main()
