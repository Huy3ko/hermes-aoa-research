"""Sandbox network bridge: expose only the lab capture proxy via a Unix socket.

Runs INSIDE a PrivateNetwork systemd unit (no external network). The host side
socat listens on the Unix socket and forwards to 127.0.0.1:8765 (capture proxy).
This wrapper starts a local loopback listener on 8765 inside the private
network namespace and then executes the lab launcher normally.
"""
import os
import socket
import subprocess
import sys
import time


def main():
    if len(sys.argv) < 2:
        print("usage: in_sandbox_bridge.py <unix_socket> <command> [args...]", file=sys.stderr)
        return 2
    sock_path = sys.argv[1]
    cmd = sys.argv[2:]
    if not cmd:
        return 2
    if not os.path.exists(sock_path):
        print(f"sandbox bridge socket missing: {sock_path}", file=sys.stderr)
        return 3
    socat = subprocess.Popen(
        ["socat", "TCP4-LISTEN:8765,bind=127.0.0.1,reuseaddr,fork", f"UNIX-CONNECT:{sock_path}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        # Wait for the loopback listener inside the private namespace.
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", 8765), timeout=0.1):
                    break
            except OSError:
                if socat.poll() is not None:
                    print("sandbox bridge socat exited early", file=sys.stderr)
                    return 4
                time.sleep(0.05)
        r = subprocess.run(cmd, env=os.environ.copy())
        return r.returncode
    finally:
        try:
            socat.terminate()
            socat.wait(timeout=2)
        except Exception:
            try:
                socat.kill()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
