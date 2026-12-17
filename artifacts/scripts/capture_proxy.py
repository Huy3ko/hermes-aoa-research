#!/usr/bin/env python3
"""Local OpenAI-compatible capture proxy for Hermes Adaptive Lab.

Security: binds 127.0.0.1:8765 only, forwards /v1/* to opencode.ai/zen/go/v1/*,
never records Authorization/cookie headers, stores captures with mode 0600 in
0700 directories. Captures are confidential: only fixture prompts are allowed
until an OS sandbox exists.

Timing (kept separate):
  ttfb_ms  = time until the FIRST response body byte from upstream (proxy TTFB)
  ttfct_ms = time until the first non-empty content delta in the SSE stream
             (time to first content token as observed on the wire)
  ttfct_ms is null if no content delta was seen (e.g. non-stream response).
"""
import http.client
import http.server
import json
import os
import re
import threading
import time
from pathlib import Path

UPSTREAM_HOST = "opencode.ai"
UPSTREAM_PREFIX = "/zen/go"
LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = int(os.environ.get("LAB_PROXY_PORT", "8765"))
ROOT = Path(os.environ.get("LAB_PROXY_CAPTURE", "<AOA_LAB_ROOT>/results/phase0"))
RUN_ID = os.environ.get("LAB_RUN_ID", time.strftime("%Y%m%d-%H%M%S"))
_lock = threading.Lock()
_seq = 0
_RUN_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _secure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _secure_write(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _run_dir(run_id: str) -> Path:
    safe = _RUN_RE.sub("_", run_id or RUN_ID).strip("._") or RUN_ID
    return _secure_dir(ROOT / safe)


def _next_seq():
    global _seq
    with _lock:
        _seq += 1
        return _seq


def _agent_role(body_json):
    """Classify a captured request as parent/child/probe without changing it.

    Hermes' child system prompt starts with the fixed sentence below
    (agent/subagents/progress.py::_build_child_system_prompt). Parent vs child
    separation is needed for Phase 5 total-cost accounting.
    """
    if not isinstance(body_json, dict):
        return "unknown"
    msgs = body_json.get("messages")
    if not isinstance(msgs, list) or not msgs:
        return "probe" if body_json.get("name") and len(body_json) == 1 else "unknown"
    for m in msgs[:2]:
        if not isinstance(m, dict):
            continue
        c = m.get("content")
        text = c if isinstance(c, str) else " ".join(
            str(p.get("text", "")) for p in c if isinstance(p, dict)
        ) if isinstance(c, list) else ""
        if "You are a focused subagent working on a specific delegated task." in text:
            return "child"
    return "parent"


def _sse_usage(raw: bytes):
    usage = None
    model = None
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
        except Exception:
            continue
        if isinstance(obj, dict):
            if obj.get("usage"):
                usage = obj["usage"]
            if obj.get("model"):
                model = obj["model"]
    return usage, model


def _delta_content_from_line(line: bytes):
    """Return (content_text, reasoning_text) from one SSE data line, or (None, None)."""
    if not line.startswith(b"data:"):
        return None, None
    data = line[5:].strip()
    if not data or data == b"[DONE]":
        return None, None
    try:
        obj = json.loads(data.decode("utf-8", "replace"))
    except Exception:
        return None, None
    if not isinstance(obj, dict):
        return None, None
    content = None
    reasoning = None
    for ch in obj.get("choices") or []:
        if not isinstance(ch, dict):
            continue
        delta = ch.get("delta") or ch.get("message") or {}
        if isinstance(delta, dict):
            c = delta.get("content")
            if isinstance(c, str) and c:
                content = c
            elif isinstance(c, list):
                for p in c:
                    if isinstance(p, dict) and p.get("type") == "text" and p.get("text"):
                        content = p["text"]
                        break
            r = delta.get("reasoning_content") or delta.get("reasoning")
            if isinstance(r, str) and r and reasoning is None:
                reasoning = r
        t = ch.get("text")
        if isinstance(t, str) and t:
            content = t
    return content, reasoning


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        seq = _next_seq()
        run_id = self.headers.get("X-Lab-Run-Id") or RUN_ID
        out_dir = _run_dir(run_id)
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if length else b""
        try:
            body_json = json.loads(body.decode("utf-8"))
        except Exception:
            body_json = None
        req_path = out_dir / f"request-{seq:04d}.json"
        meta_path = out_dir / f"meta-{seq:04d}.json"
        _secure_write(req_path, body)
        # Forward to https://opencode.ai/zen/go/v1/...
        target_path = UPSTREAM_PREFIX + self.path
        headers = {}
        for k, v in self.headers.items():
            lk = k.lower()
            if lk in ("host", "content-length", "accept-encoding", "connection", "transfer-encoding"):
                continue
            headers[k] = v
        headers["Content-Length"] = str(len(body))
        headers["Accept-Encoding"] = "identity"
        status = 502
        resp_body = bytearray()
        resp_headers = []
        ttfb_ms = None
        ttfct_ms = None
        ttreason_ms = None
        error = None
        conn = None
        sse_buf = b""
        t0 = time.perf_counter()
        try:
            conn = http.client.HTTPSConnection(UPSTREAM_HOST, timeout=600)
            conn.request("POST", target_path, body=body, headers=headers)
            resp = conn.getresponse()
            status = resp.status
            resp_headers = list(resp.getheaders())
            self.send_response(status)
            chunked = any(k.lower() == "transfer-encoding" and "chunked" in v.lower() for k, v in resp_headers)
            content_length = next((v for k, v in resp_headers if k.lower() == "content-length"), None)
            for k, v in resp_headers:
                if k.lower() in ("transfer-encoding", "content-length", "connection"):
                    continue
                self.send_header(k, v)
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            elif content_length is not None:
                self.send_header("Content-Length", content_length)
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                now_ms = round((time.perf_counter() - t0) * 1000, 1)
                if ttfb_ms is None:
                    ttfb_ms = now_ms
                if len(resp_body) < 8_000_000:
                    resp_body.extend(chunk)
                # incremental SSE parsing for first content token
                sse_buf += chunk
                while b"\n" in sse_buf:
                    line, sse_buf = sse_buf.split(b"\n", 1)
                    if ttfct_ms is None or ttreason_ms is None:
                        content, reasoning = _delta_content_from_line(line)
                        if content and ttfct_ms is None:
                            ttfct_ms = now_ms
                        if reasoning and ttreason_ms is None:
                            ttreason_ms = now_ms
                if chunked:
                    self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                else:
                    self.wfile.write(chunk)
                self.wfile.flush()
            # flush a trailing SSE line that arrived without a final newline
            if sse_buf and (ttfct_ms is None or ttreason_ms is None):
                end_ms = round((time.perf_counter() - t0) * 1000, 1)
                content, reasoning = _delta_content_from_line(sse_buf)
                if content and ttfct_ms is None:
                    ttfct_ms = end_ms
                if reasoning and ttreason_ms is None:
                    ttreason_ms = end_ms
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            try:
                if not self.wfile.closed:
                    self.send_error(502, error)
            except Exception:
                pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        total_ms = round((time.perf_counter() - t0) * 1000, 1)
        usage, model = _sse_usage(bytes(resp_body))
        if usage is None and resp_body:
            try:
                obj = json.loads(resp_body.decode("utf-8", "replace"))
                usage = obj.get("usage") if isinstance(obj, dict) else None
                model = obj.get("model") if isinstance(obj, dict) else None
                if isinstance(obj, dict) and ttfct_ms is None:
                    for ch in obj.get("choices") or []:
                        msg = (ch or {}).get("message") or {}
                        if msg.get("content"):
                            ttfct_ms = total_ms
                            break
            except Exception:
                pass
        meta = {
            "seq": seq,
            "run_id": run_id,
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "path": self.path,
            "target_path": target_path,
            "status": status,
            "ttfb_ms": ttfb_ms,
            "ttfct_ms": ttfct_ms,
            "tt_reasoning_ms": ttreason_ms,
            "ttft_ms": ttfb_ms,  # deprecated alias: older captures called proxy TTFB "ttft_ms"
            "total_ms": total_ms,
            "usage": usage,
            "model": model,
            "error": error,
            "request_bytes": len(body),
            "request_json_ok": body_json is not None,
            "agent_role": _agent_role(body_json),
            "hermes_session_id": self.headers.get("X-Hermes-Session") or self.headers.get("X-Hermes-Session-Id") or "",
            "hermes_parent_session_id": self.headers.get("X-Hermes-Parent-Session") or "",
            "response_bytes": len(resp_body),
        }
        _secure_write(meta_path, json.dumps(meta, indent=2, ensure_ascii=False).encode())


if __name__ == "__main__":
    _secure_dir(ROOT)
    print(
        f"capture proxy on http://{LISTEN_HOST}:{LISTEN_PORT} -> https://{UPSTREAM_HOST}{UPSTREAM_PREFIX} ; captures -> {ROOT} (default run {RUN_ID})",
        flush=True,
    )
    http.server.ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler).serve_forever()
