#!/usr/bin/env python3
"""Phase 7 baseline arm: one serialized session path (the Hermes-like blocking pattern).

The worker loop holds the session lock while a step runs; a status request must acquire
the same lock before it can be answered. That is the variable under test: answering
shares the execution path instead of a separate core reading versioned state.
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class State:
    lock = threading.Lock()
    step = 0
    total = 5
    status = "running"
    version = 1
    updated_at = time.time()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *a):
        return

    def _j(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/health"):
            return self._j(200, {"ok": True})
        with State.lock:  # blocks until the running step releases the session
            st = State.step
            status = State.status
            ver = State.version
            total = State.total
        ts = time.strftime("%H:%M:%S", time.localtime(State.updated_at))
        return self._j(200, {"answer": f"Stand {ts} · Aufgabe blocked · Status {status} · "
                                       f"Schritt {st}/{total} · Version {ver}",
                             "step": st, "version": ver, "status": status, "known": True})


def worker(steps, step_sec):
    for s in range(1, steps + 1):
        with State.lock:  # serialized: the whole step is the critical section
            State.step = s
            State.version += 1
            State.updated_at = time.time()
            time.sleep(step_sec)
    with State.lock:
        State.status = "done"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--port-file", required=True)
    ap.add_argument("--steps", type=int, default=5)
    ap.add_argument("--step-sec", type=float, default=0.5)
    a = ap.parse_args()
    State.total = a.steps
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    srv.daemon_threads = True
    with open(a.port_file, "w") as f:
        f.write(str(srv.server_address[1]))
    t = threading.Thread(target=worker, args=(a.steps, a.step_sec), daemon=True)
    t.start()
    print(json.dumps({"ready": True, "port": srv.server_address[1], "pid": os.getpid()}), flush=True)
    srv.serve_forever(poll_interval=0.05)


if __name__ == "__main__":
    main()
