#!/usr/bin/env python3
"""Phase 7 fault-isolation probe for plugin/extension faults.

Modes:
  unguarded_main    - a faulty plugin hook raises in the main thread at startup (in-process, no boundary)
  unguarded_request - faulty hook raises inside a request handler (in-process thread, no try/except)
  guarded_request   - faulty hook called behind try/except (fail-open + degraded flag)
  isolated_ext      - extension runs as a separate process; its crash leaves the host healthy and disabled it
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def faulty_plugin_hook():
    raise RuntimeError("faulty plugin: hook exploded")


class State:
    mode = "guarded_request"
    ext_proc = None
    ext_disabled = False
    hook_errors = 0
    requests = 0
    started = time.time()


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
        State.requests += 1
        if self.path == "/health":
            return self._j(200, {"ok": True, "mode": State.mode, "ext_disabled": State.ext_disabled,
                                 "uptime_s": round(time.time() - State.started, 3)})
        if self.path == "/status":
            State.hook_errors += 1 if State.mode == "isolated_ext" and State.ext_disabled else 0
            if State.mode == "unguarded_request":
                faulty_plugin_hook()  # uncaught: the request fails
            if State.mode == "guarded_request":
                try:
                    faulty_plugin_hook()
                except Exception as e:
                    State.hook_errors += 1
                    return self._j(200, {"ok": True, "degraded": "plugin_error", "error": type(e).__name__})
            if State.mode == "isolated_ext":
                if State.ext_proc is None or State.ext_proc.poll() is not None:
                    State.ext_disabled = True
                    return self._j(200, {"ok": True, "extension": "disabled_by_crash", "answer_from_core": True})
                return self._j(200, {"ok": True, "extension": "running"})
            return self._j(200, {"ok": True})
        return self._j(404, {"error": "nope"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True,
                    choices=["unguarded_main", "unguarded_request", "guarded_request", "isolated_ext"])
    ap.add_argument("--port-file", required=True)
    ap.add_argument("--ext-script", default="")
    a = ap.parse_args()
    State.mode = a.mode
    if a.mode == "unguarded_main":
        # hook runs in the main thread at startup, no boundary: the whole host dies
        faulty_plugin_hook()
    if a.mode == "isolated_ext":
        State.ext_proc = subprocess.Popen([sys.executable, a.ext_script, "--fail", "1"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    with open(a.port_file, "w") as f:
        f.write(str(srv.server_address[1]))
    print(json.dumps({"ready": True, "port": srv.server_address[1], "pid": os.getpid()}), flush=True)
    srv.serve_forever(poll_interval=0.05)


if __name__ == "__main__":
    main()
