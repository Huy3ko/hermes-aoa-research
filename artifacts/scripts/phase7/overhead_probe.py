#!/usr/bin/env python3
"""Phase 7 overhead probe: cost of the protection mechanisms themselves.

Measures (a) startup cost plain process vs systemd-run cgroup scope, (b) core RSS/CPU and
poller CPU at 20 status queries/s for 5 s, (c) extra processes/threads.
"""
from __future__ import annotations

import json
import os
import resource
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

LAB = Path("<AOA_LAB_ROOT>")
HERE = LAB / "scripts/phase7"
PY = sys.executable
WORK = LAB / "work/phase7-overhead"
OUT = LAB / "results/phase7-overhead"


def wait_ready(proc, pf, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            raise RuntimeError("core exited")
        if pf.exists() and pf.read_text().strip():
            port = int(pf.read_text().strip())
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as r:
                    if r.status == 200:
                        return port
            except Exception:
                pass
        time.sleep(0.002)
    raise RuntimeError("timeout")


def start(d, scoped):
    db, pf = d / "state.db", d / "core.port"
    if pf.exists():
        pf.unlink()
    cmd = [PY, str(HERE / "interaction_core.py"), "--db", str(db), "--port-file", str(pf)]
    if scoped:
        cmd = ["systemd-run", "--user", "--quiet", "--scope", "--collect",
               "-p", "MemoryMax=96M", "-p", "CPUQuota=100%", "-p", "TasksMax=64", "--"] + cmd
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port = wait_ready(p, pf)
    return p, port


def cpu_of(pid):
    st = Path(f"/proc/{pid}/stat").read_text().split()
    return (int(st[13]) + int(st[14])) / os.sysconf(os.sysconf_name if False else os.sysconf_names["SC_CLK_TCK"])


def rss_of(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"startup": {}, "poll": {}}
    for name, scoped in (("plain", False), ("cgroup_scope", True)):
        times = []
        for i in range(5):
            d = WORK / f"start-{name}-{i}"
            d.mkdir(parents=True)
            t0 = time.time()
            p, port = start(d, scoped)
            times.append(round((time.time() - t0) * 1000, 2))
            p.terminate()
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()
        res["startup"][name] = times + [round(sum(times) / len(times), 2)]

    d = WORK / "poll"
    d.mkdir(parents=True)
    p, port = start(d, True)
    url = f"http://127.0.0.1:{port}"
    # seed a task
    req = urllib.request.Request(url + "/task", data=json.dumps({"task_id": "T", "total_steps": 5}).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=2).read()
    cpu0, rss0 = cpu_of(p.pid), rss_of(p.pid)
    r0 = resource.getrusage(resource.RUSAGE_SELF)
    n, errs = 0, 0
    lat = []
    t_end = time.time() + 5.0
    while time.time() < t_end:
        q = time.time()
        try:
            with urllib.request.urlopen(url + "/status?task_id=T", timeout=1) as r:
                r.read(); n += 1
        except Exception:
            errs += 1
        lat.append((time.time() - q) * 1000)
        time.sleep(0.05)
    r1 = resource.getrusage(resource.RUSAGE_SELF)
    cpu1, rss1 = cpu_of(p.pid), rss_of(p.pid)
    lat.sort()
    threads = len(list(Path(f"/proc/{p.pid}/task").iterdir()))
    res["poll"] = {
        "duration_s": 5.0, "queries": n, "errors": errs, "qps": round(n / 5.0, 2),
        "latency_p50_ms": round(lat[len(lat) // 2], 3), "latency_p95_ms": round(lat[int(0.95 * (len(lat) - 1))], 3),
        "core_cpu_s": round(cpu1 - cpu0, 4), "core_rss_kb_start": rss0, "core_rss_kb_end": rss1,
        "poller_cpu_s": round((r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime), 4),
        "core_threads": threads,
    }
    p.terminate()
    try:
        p.wait(timeout=5)
    except Exception:
        p.kill()
    # count processes spawned per worker scope (systemd-run is exec'd: no extra wrapper process)
    (OUT / "results.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
