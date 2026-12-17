#!/usr/bin/env python3
"""Phase 8 lab: Interaction Core (Phase 7 core) + optional LLM interaction path (/ask) + task contracts/budgets.

Phase-7 behaviour (deterministic /status, /controls, /claim, actions) is unchanged; /ask GET stays
deterministic. New: POST /ask asks the model (bounded, state-grounded), contracts + budgets in store.

Owns a versioned, event-based task state in SQLite (WAL, synchronous=FULL) and answers
status questions deterministically. Writes happen through CAS (expected_version) so two
writers cannot silently overwrite each other. Typed control events and an idempotency
ledger for external actions live in the same authoritative store.

Lab-only. stdlib only. No production connection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

CONTROL_TYPES = {"correct", "pause", "resume", "abort", "priority"}
STATUSES = {"queued", "running", "paused", "aborted", "done", "failed"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  task_id TEXT PRIMARY KEY,
  version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL,
  step TEXT,
  progress_current INTEGER NOT NULL DEFAULT 0,
  progress_total INTEGER NOT NULL DEFAULT 0,
  summary TEXT NOT NULL DEFAULT '',
  owner TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id TEXT,
  ts REAL NOT NULL,
  kind TEXT NOT NULL,
  type TEXT NOT NULL,
  version INTEGER,
  payload TEXT
);
CREATE TABLE IF NOT EXISTS controls (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id TEXT NOT NULL,
  ts REAL NOT NULL,
  type TEXT NOT NULL,
  payload TEXT,
  base_version INTEGER,
  consumed_at REAL,
  consumed_by TEXT
);
CREATE TABLE IF NOT EXISTS actions (
  idempotency_key TEXT PRIMARY KEY,
  task_id TEXT,
  kind TEXT,
  result TEXT,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS build_info (
  k TEXT PRIMARY KEY, v TEXT
);
CREATE TABLE IF NOT EXISTS contracts (
  task_id TEXT PRIMARY KEY,
  contract TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_asks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id TEXT,
  ts REAL NOT NULL,
  question TEXT,
  answer TEXT,
  model TEXT,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  total_tokens INTEGER,
  latency_ms REAL
);
"""
META = {
    "name": "interaction-core",
    "protocol": "v1",
    "role": "deterministic interaction path; reads versioned task state; no LLM",
    "writes": ["progress(CAS)", "state(CAS)", "control events", "action ledger"],
}


class Store:
    def __init__(self, db_path: str, stale_after: float = 5.0):
        self.db_path = db_path
        self.stale_after = stale_after
        self.lock = threading.Lock()
        self._local = threading.local()
        c = self.conn
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=FULL")
        c.execute("PRAGMA busy_timeout=10000")
        c.executescript(SCHEMA)
        c.execute("INSERT OR IGNORE INTO build_info(k,v) VALUES('schema_version','1')")
        c.execute("INSERT OR IGNORE INTO build_info(k,v) VALUES('instance_id',?)", (uuid.uuid4().hex,))
        self.started = time.time()
        self.requests = 0
        self.first_request_at = None

    @property
    def conn(self):
        """Per-thread SQLite connection: concurrent requests never share one cursor."""
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None, timeout=10.0)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA busy_timeout=10000")
            c.execute("PRAGMA synchronous=FULL")
            self._local.conn = c
        return c

    # -- helpers ------------------------------------------------------------
    def _tx(self):
        return self.conn  # autocommit mode; explicit BEGIN/COMMIT below

    def row(self, task_id):
        return self.conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()

    def describe(self, task_id):
        r = self.row(task_id)
        if r is None:
            return {
                "task_id": task_id,
                "known": False,
                "answer": f"Aufgabe {task_id} ist dem Interaktions-Core nicht bekannt (kein Eintrag im gemeinsamen Zustand).",
                "source": "interaction-core/sqlite",
            }
        now = time.time()
        age = now - r["updated_at"]
        stale = age > self.stale_after and r["status"] == "running"
        ts = datetime.fromtimestamp(r["updated_at"], tz=timezone.utc).astimezone().strftime("%H:%M:%S")
        answer = (
            f"Stand {ts} · Aufgabe {r['task_id']} · Status {r['status']} · "
            f"Schritt {r['progress_current']}/{r['progress_total']} · Version {r['version']}"
        )
        if stale:
            answer += f" · ACHTUNG: seit {age:.1f} s keine Aktualisierung (Status möglicherweise veraltet)"
        return {
            "task_id": r["task_id"],
            "known": True,
            "answer": answer,
            "status": r["status"],
            "step": r["step"],
            "progress_current": r["progress_current"],
            "progress_total": r["progress_total"],
            "version": r["version"],
            "summary": r["summary"],
            "updated_at": r["updated_at"],
            "age_s": round(age, 3),
            "stale": bool(stale),
            "source": "interaction-core/sqlite",
        }


    def contract(self, task_id):
        r = self.conn.execute("SELECT contract FROM contracts WHERE task_id=?", (task_id,)).fetchone()
        if r is None:
            return None
        try:
            return json.loads(r["contract"])
        except Exception:
            return None

    def llm_usage(self, task_id):
        r = self.conn.execute(
            "SELECT COUNT(*) c, COALESCE(SUM(total_tokens),0) t FROM llm_asks WHERE task_id=?",
            (task_id,)).fetchone()
        return {"llm_asks_used": int(r["c"]), "llm_tokens_used": int(r["t"])}

    def budget_state(self, task_id):
        c = self.contract(task_id)
        u = self.llm_usage(task_id)
        b = (c or {}).get("budget", {}) if isinstance(c, dict) else {}
        return {"task_id": task_id, "contract": c, "used": u, "budget": b,
                "remaining_asks": (b.get("llm_asks") - u["llm_asks_used"]) if b.get("llm_asks") is not None else None,
                "remaining_tokens": (b.get("llm_tokens") - u["llm_tokens_used"]) if b.get("llm_tokens") is not None else None}


def now():
    return time.time()


class Handler(BaseHTTPRequestHandler):
    store: Store = None  # type: ignore
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return  # quiet

    # -- io -----------------------------------------------------------------
    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode())
        except Exception:
            return {}

    def do_GET(self):
        s = self.store
        s.requests += 1
        if s.first_request_at is None:
            s.first_request_at = now()
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/health":
                return self._json(200, {"ok": True, "pid": os.getpid(), "uptime_s": round(now() - s.started, 3),
                                        "protocol": META["protocol"], "instance_id":
                                        s.conn.execute("SELECT v FROM build_info WHERE k='instance_id'").fetchone()[0]})
            if u.path == "/meta":
                return self._json(200, META)
            if u.path == "/status":
                tid = (q.get("task_id") or [None])[0]
                if tid:
                    return self._json(200, s.describe(tid))
                rows = s.conn.execute("SELECT * FROM tasks ORDER BY updated_at DESC").fetchall()
                return self._json(200, {"tasks": [dict(r) for r in rows]})
            if u.path == "/ask":
                tid = (q.get("task_id") or [""])[0]
                topic = (q.get("topic") or [""])[0]
                d = s.describe(tid)
                allowed = {
                    "status": ("status",), "step": ("step",), "version": ("version",),
                    "progress": ("progress_current", "progress_total"), "summary": ("summary",),
                    "updated_at": ("updated_at",), "stale": ("stale",), "age": ("age_s",),
                }
                if d.get("known") and topic in allowed:
                    return self._json(200, {"topic": topic, "known": True,
                                            "value": {k: d[k] for k in allowed[topic]},
                                            "source": "interaction-core/sqlite", "version": d["version"]})
                if d.get("known") and topic not in allowed:
                    return self._json(200, {
                        "topic": topic, "known": False,
                        "answer": "Diese Information liegt nicht im gemeinsamen Zustand (nur im Worker). "
                                  "Ich antworte darauf nicht; sie gehört zum laufenden Task oder zum Ergebnis.",
                        "honest": True,
                    })
                return self._json(200, {"topic": topic, "known": False, "answer": d["answer"]})
            if u.path == "/controls":
                tid = (q.get("task_id") or [""])[0]
                after = int((q.get("after_seq") or ["0"])[0])
                rows = s.conn.execute(
                    "SELECT * FROM controls WHERE task_id=? AND seq>? ORDER BY seq", (tid, after)).fetchall()
                return self._json(200, {"controls": [dict(r) for r in rows]})
            if u.path == "/actions":
                tid = (q.get("task_id") or [None])[0]
                if tid:
                    rows = s.conn.execute("SELECT * FROM actions WHERE task_id=? ORDER BY created_at", (tid,)).fetchall()
                else:
                    rows = s.conn.execute("SELECT * FROM actions ORDER BY created_at").fetchall()
                return self._json(200, {"actions": [dict(r) for r in rows], "count": len(rows)})
            if u.path == "/events":
                tid = (q.get("task_id") or [""])[0]
                after = int((q.get("after_seq") or ["0"])[0])
                rows = s.conn.execute(
                    "SELECT * FROM events WHERE task_id=? AND seq>? ORDER BY seq", (tid, after)).fetchall()
                return self._json(200, {"events": [dict(r) for r in rows]})
            if u.path == "/metrics":
                return self._json(200, {"requests": s.requests, "uptime_s": round(now() - s.started, 3),
                                        "tasks": s.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
                                        "events": s.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                                        "controls": s.conn.execute("SELECT COUNT(*) FROM controls").fetchone()[0],
                                        "actions": s.conn.execute("SELECT COUNT(*) FROM actions").fetchone()[0]})
            if u.path == "/budget":
                tid = (q.get("task_id") or [""])[0]
                return self._json(200, s.budget_state(tid))
            return self._json(404, {"error": "unknown path"})
        except Exception as e:  # never crash the core on a bad request
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        s = self.store
        s.requests += 1
        u = urlparse(self.path)
        b = self._body()
        try:
            if u.path == "/task":
                tid = b.get("task_id")
                if not tid:
                    return self._json(400, {"error": "task_id required"})
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    r = s.row(tid)
                    if r is None:
                        t = now()
                        s.conn.execute(
                            "INSERT INTO tasks(task_id,version,status,step,progress_current,progress_total,summary,owner,created_at,updated_at) "
                            "VALUES(?,1,?,?,?,?,?,?,?,?)",
                            (tid, b.get("status", "queued"), b.get("step", "init"), int(b.get("current", 0)),
                             int(b.get("total_steps", 0)), b.get("summary", ""), b.get("owner"), t, t))
                        s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                       (tid, t, "state", "created", 1, json.dumps({"total": b.get("total_steps", 0)})))
                        if b.get("contract") is not None:
                            s.conn.execute("INSERT OR REPLACE INTO contracts(task_id,contract,created_at) VALUES(?,?,?)",
                                           (tid, json.dumps(b["contract"], ensure_ascii=False), t))
                        s.conn.execute("COMMIT")
                        out = dict(s.row(tid))
                        out["created"] = True
                        return self._json(201, out)
                    if b.get("contract") is not None:
                        s.conn.execute("INSERT OR REPLACE INTO contracts(task_id,contract,created_at) VALUES(?,?,?)",
                                       (tid, json.dumps(b["contract"], ensure_ascii=False), now()))
                    s.conn.execute("COMMIT")
                    out = dict(r)
                    out["created"] = False
                    return self._json(200, out)
            if u.path.startswith("/task/") and u.path.endswith("/progress"):
                tid = u.path[len("/task/"):-len("/progress")]
                ev = int(b.get("expected_version"))
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    r = s.row(tid)
                    if r is None:
                        s.conn.execute("ROLLBACK")
                        return self._json(404, {"error": "unknown task"})
                    if r["version"] != ev:
                        s.conn.execute("ROLLBACK")
                        return self._json(409, {"error": "version_conflict", "current": dict(r)})
                    t = now()
                    nv = ev + 1
                    s.conn.execute(
                        "UPDATE tasks SET version=?, status=?, step=?, progress_current=?, progress_total=?, summary=?, updated_at=? WHERE task_id=?",
                        (nv, b.get("status", r["status"]), b.get("step", r["step"]),
                         int(b.get("current", r["progress_current"])), int(b.get("total", r["progress_total"])),
                         b.get("summary", r["summary"]), t, tid))
                    s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                   (tid, t, "state", "progress", nv,
                                    json.dumps({"step": b.get("step"), "current": b.get("current")})))
                    s.conn.execute("COMMIT")
                    return self._json(200, dict(s.row(tid)))
            if u.path.startswith("/task/") and u.path.endswith("/state"):
                tid = u.path[len("/task/"):-len("/state")]
                ev = int(b.get("expected_version"))
                st = b.get("status")
                if st not in STATUSES:
                    return self._json(400, {"error": f"status must be one of {sorted(STATUSES)}"})
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    r = s.row(tid)
                    if r is None:
                        s.conn.execute("ROLLBACK")
                        return self._json(404, {"error": "unknown task"})
                    if r["version"] != ev:
                        s.conn.execute("ROLLBACK")
                        return self._json(409, {"error": "version_conflict", "current": dict(r)})
                    t = now()
                    nv = ev + 1
                    s.conn.execute("UPDATE tasks SET version=?, status=?, summary=?, updated_at=? WHERE task_id=?",
                                   (nv, st, b.get("summary", r["summary"]), t, tid))
                    s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                   (tid, t, "state", "terminal", nv, json.dumps({"status": st, "summary": b.get("summary", "")})))
                    s.conn.execute("COMMIT")
                    return self._json(200, dict(s.row(tid)))
            if u.path == "/control":
                tid = b.get("task_id")
                ct = b.get("type")
                if not tid or ct not in CONTROL_TYPES:
                    return self._json(400, {"error": f"task_id and type in {sorted(CONTROL_TYPES)} required"})
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    r = s.row(tid)
                    if r is None:
                        s.conn.execute("ROLLBACK")
                        return self._json(404, {"error": "unknown task"})
                    if b.get("expected_version") is not None and int(b["expected_version"]) != r["version"]:
                        s.conn.execute("ROLLBACK")
                        return self._json(409, {"error": "stale_control", "current_version": r["version"]})
                    t = now()
                    cur = s.conn.execute(
                        "INSERT INTO controls(task_id,ts,type,payload,base_version) VALUES(?,?,?,?,?)",
                        (tid, t, ct, json.dumps(b.get("payload", {})), r["version"]))
                    seq = cur.lastrowid
                    s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                   (tid, t, "control", ct, r["version"], json.dumps({"seq": seq, "payload": b.get("payload", {})})))
                    if ct == "abort":
                        nv = r["version"] + 1
                        s.conn.execute("UPDATE tasks SET version=?, status='aborted', summary=?, updated_at=? WHERE task_id=?",
                                       (nv, "aborted by control event", t, tid))
                        s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                       (tid, t, "state", "abort_requested", nv, json.dumps({"seq": seq})))
                    s.conn.execute("COMMIT")
                    return self._json(201, {"accepted": True, "seq": seq, "task_id": tid, "type": ct})
            if u.path == "/controls/ack":
                seq = int(b.get("seq"))
                by = b.get("by", "worker")
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    cur = s.conn.execute(
                        "UPDATE controls SET consumed_at=?, consumed_by=? WHERE seq=? AND consumed_at IS NULL",
                        (now(), by, seq))
                    s.conn.execute("COMMIT")
                    return self._json(200, {"acked": cur.rowcount == 1, "seq": seq, "already_consumed": cur.rowcount == 0})
            if u.path.startswith("/task/") and u.path.endswith("/action"):
                tid = u.path[len("/task/"):-len("/action")]
                key = b.get("idempotency_key")
                if not key:
                    return self._json(400, {"error": "idempotency_key required"})
                kind = b.get("kind", "generic")
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    ex = s.conn.execute("SELECT * FROM actions WHERE idempotency_key=?", (key,)).fetchone()
                    if ex is not None:
                        s.conn.execute("COMMIT")
                        return self._json(200, {"duplicate": True, "executed": False, "action": dict(ex)})
                    t = now()
                    result = hashlib.sha256(f"{tid}:{key}:{kind}".encode()).hexdigest()[:16]
                    s.conn.execute("INSERT INTO actions(idempotency_key,task_id,kind,result,created_at) VALUES(?,?,?,?,?)",
                                   (key, tid, kind, result, t))
                    s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                   (tid, t, "action", kind, None, json.dumps({"key": key, "result": result})))
                    s.conn.execute("COMMIT")
                    return self._json(201, {"duplicate": False, "executed": True, "result": result,
                                            "idempotency_key": key, "task_id": tid})
            if u.path == "/claim":
                tid = b.get("task_id")
                owner = b.get("owner")
                with s.lock:
                    s.conn.execute("BEGIN IMMEDIATE")
                    r = s.row(tid)
                    if r is None:
                        s.conn.execute("ROLLBACK")
                        return self._json(404, {"error": "unknown task"})
                    if r["owner"] and r["owner"] != owner:
                        # a dead owner's lease may be taken over once its state is stale
                        if time.time() - r["updated_at"] > s.stale_after:
                            s.conn.execute("UPDATE tasks SET owner=? WHERE task_id=?", (owner, tid))
                            s.conn.execute("INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)",
                                           (tid, now(), "state", "owner_takeover", r["version"],
                                            json.dumps({"from": r["owner"], "to": owner})))
                            s.conn.execute("COMMIT")
                            return self._json(200, {"claimed": True, "task_id": tid, "owner": owner,
                                                    "takeover_from": r["owner"]})
                        s.conn.execute("ROLLBACK")
                        return self._json(409, {"error": "already_owned", "owner": r["owner"]})
                    s.conn.execute("UPDATE tasks SET owner=? WHERE task_id=?", (owner, tid))
                    s.conn.execute("COMMIT")
                    return self._json(200, {"claimed": True, "task_id": tid, "owner": owner})
            if u.path == "/ask":
                return self.handle_llm_ask(b)
            return self._json(404, {"error": "unknown path"})
        except Exception as e:
            import traceback
            print("POST_ERROR", self.path, traceback.format_exc(), file=sys.stderr, flush=True)
            try:
                s.conn.execute("ROLLBACK")
            except Exception:
                pass
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})


    # -- E8.1: LLM interaction path (state-grounded) --------------------------
    llm_url = 'https://opencode.ai/zen/go/v1/chat/completions'
    llm_model = 'deepseek-v4.1-flash'
    llm_key_file = ''
    llm_timeout = 40.0
    llm_max_tokens = 220

    def _llm_key(self):
        env = os.environ.get('OPENCODE_GO_API_KEY')
        if env:
            return env
        kf = self.llm_key_file
        if kf and os.path.exists(kf):
            for line in open(kf, encoding='utf-8', errors='ignore'):
                line = line.strip()
                if line.startswith('OPENCODE_GO_API_KEY='):
                    v = line.split('=', 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
        return ''

    def handle_llm_ask(self, b):
        s = self.store
        tid = str(b.get('task_id') or '')
        question = str(b.get('question') or '').strip()
        if not question:
            return self._json(400, {'error': 'question required'})
        bud = s.budget_state(tid) if tid else {'budget': {}, 'used': {'llm_asks_used': 0, 'llm_tokens_used': 0}}
        bgt = bud.get('budget') or {}
        used = bud.get('used') or {}
        if bgt.get('llm_asks') is not None and used.get('llm_asks_used', 0) >= int(bgt['llm_asks']):
            return self._json(429, {'error': 'budget_exhausted', 'which': 'llm_asks',
                                    'used': used.get('llm_asks_used'), 'limit': bgt['llm_asks']})
        if bgt.get('llm_tokens') is not None and used.get('llm_tokens_used', 0) >= int(bgt['llm_tokens']):
            return self._json(429, {'error': 'budget_exhausted', 'which': 'llm_tokens',
                                    'used': used.get('llm_tokens_used'), 'limit': bgt['llm_tokens']})
        d = s.describe(tid) if tid else {'known': False}
        contract = s.contract(tid) if tid else None
        state = {k: d.get(k) for k in ('known', 'status', 'step', 'progress_current', 'progress_total',
                                       'version', 'summary', 'stale', 'age_s')}
        goal = str(contract.get('goal', ''))[:400] if isinstance(contract, dict) else ''
        sys_prompt = ('Du bist der Interaktionspfad eines Task-Cores. Antworte NUR anhand des '
                      'gegebenen Task-Zustands. Erfinde keine Zahlen, Schritte oder Namen. Fehlt '
                      'eine Angabe, sage das ausdrücklich. Antworte in höchstens 3 kurzen Sätzen, Deutsch.')
        user_prompt = ('Task-Vertrag (Ziel): ' + (goal or '(kein Vertrag)') + '\n'
                       'Autoritativer Task-Zustand (JSON): ' + json.dumps(state, ensure_ascii=False) + '\n'
                       'Frage: ' + question)
        key = self._llm_key()
        if not key:
            return self._json(500, {'error': 'llm_not_configured'})
        body = {'model': self.llm_model,
                'messages': [{'role': 'system', 'content': sys_prompt},
                             {'role': 'user', 'content': user_prompt}],
                'max_tokens': int(b.get('max_tokens') or self.llm_max_tokens),
                'reasoning_effort': 'low',
                'temperature': 0, 'stream': False}
        t0 = time.time()
        import urllib.request
        req = urllib.request.Request(self.llm_url, data=json.dumps(body).encode(), method='POST',
                                     headers={'Content-Type': 'application/json',
                                              'Authorization': 'Bearer ' + key,
                                              'User-Agent': 'HermesAgent/1.0',
                                              'HTTP-Referer': 'https://hermes-agent.nousresearch.com',
                                              'X-Title': 'Hermes Agent',
                                              'x-opencode-session': f'phase8-{tid or "neg"}-{uuid.uuid4().hex[:12]}'})
        try:
            with urllib.request.urlopen(req, timeout=float(self.llm_timeout)) as r:
                resp = json.loads(r.read().decode())
            answer = (((resp.get('choices') or [{}])[0].get('message') or {}).get('content') or '').strip()
            usage = resp.get('usage') or {}
        except Exception as e:
            latency = round((time.time() - t0) * 1000.0, 1)
            s.conn.execute('INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)',
                           (tid, now(), 'answer', 'llm_error', d.get('version'),
                            json.dumps({'error': f'{type(e).__name__}: {e}'[:300], 'ms': latency})))
            return self._json(502, {'error': 'llm_failed', 'detail': f'{type(e).__name__}: {e}'[:300]})
        latency = round((time.time() - t0) * 1000.0, 1)
        pt = int(usage.get('prompt_tokens') or 0)
        ct = int(usage.get('completion_tokens') or 0)
        tt = int(usage.get('total_tokens') or (pt + ct))
        with s.lock:
            s.conn.execute('BEGIN IMMEDIATE')
            s.conn.execute('INSERT INTO llm_asks(task_id,ts,question,answer,model,prompt_tokens,completion_tokens,total_tokens,latency_ms) '
                           'VALUES(?,?,?,?,?,?,?,?,?)',
                           (tid, now(), question[:500], answer[:2000], self.llm_model, pt, ct, tt, latency))
            s.conn.execute('INSERT INTO events(task_id,ts,kind,type,version,payload) VALUES(?,?,?,?,?,?)',
                           (tid, now(), 'answer', 'llm_answer', d.get('version'),
                            json.dumps({'question': question[:200], 'answer_len': len(answer),
                                        'total_tokens': tt, 'ms': latency})))
            s.conn.execute('COMMIT')
        return self._json(200, {'task_id': tid, 'answer': answer, 'latency_ms': latency,
                               'model': self.llm_model,
                               'usage': {'prompt_tokens': pt, 'completion_tokens': ct, 'total_tokens': tt},
                               'state_at_question': state})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--port-file", default="")
    ap.add_argument("--stale-after", type=float, default=5.0)
    ap.add_argument("--llm-url", default=os.environ.get("LAB_LLM_URL", "https://opencode.ai/zen/go/v1/chat/completions"))
    ap.add_argument("--llm-model", default=os.environ.get("LAB_LLM_MODEL", "deepseek-v4.1-flash"))
    ap.add_argument("--llm-key-file", default=os.environ.get("LAB_LLM_KEY_FILE", ""))
    ap.add_argument("--llm-timeout", type=float, default=40.0)
    ap.add_argument("--llm-max-tokens", type=int, default=300)
    args = ap.parse_args()
    store = Store(args.db, stale_after=args.stale_after)
    Handler.store = store
    Handler.llm_url = args.llm_url
    Handler.llm_model = args.llm_model
    Handler.llm_key_file = args.llm_key_file
    Handler.llm_timeout = args.llm_timeout
    Handler.llm_max_tokens = args.llm_max_tokens
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    if args.port_file:
        with open(args.port_file, "w") as f:
            f.write(str(port))
    print(json.dumps({"ready": True, "port": port, "pid": os.getpid()}), flush=True)
    try:
        srv.serve_forever(poll_interval=0.05)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
