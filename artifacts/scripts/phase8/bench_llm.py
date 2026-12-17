#!/usr/bin/env python3
"""Phase 8 E8.1 bench: LLM interaction path while the worker runs.

Arms per repeat (same running worker):
  D  deterministic /status (Phase-7 baseline)               -> ~ms latencies
  L  POST /ask (LLM, state-grounded question)               -> latency, usage, state match
  C  POST /ask + simultaneous /status probes (collision)    -> both latencies
  N  POST /ask with unknown task_id (negative control)      -> answer must admit no state

Fixture: phase-7 worker, 8 steps x 0.5 s (4.0 s run). Task carries a contract with an LLM budget.
Lab-only; no production store. Results: results/phase8-llm/results.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
HERE = LAB / 'scripts/phase8'
P7 = LAB / 'scripts/phase7'
WORK = LAB / 'work/phase8-llm'
OUT = LAB / 'results/phase8-llm'
STEPS = 8
STEP_SEC = 0.5
QUESTION = ('Erkläre kurz: Was macht der Task gerade, wo im Ablauf steht er, und was ist '
            'als Nächstes zu erwarten?')
QUESTION2 = 'Wie viele Schritte sind schon erledigt und welcher Status gilt jetzt?'
CONTRACT = {
    'goal': 'Ablauf von 8 Schritten mit idempotenter Aktion bei Schritt 2; Fortschritt per CAS.',
    'budget': {'steps': 8, 'wall_s': 6.0, 'llm_asks': 6, 'llm_tokens': 40000},
    'permissions': ['status', 'ask'],
    'output_schema': 'phase8-pty-v1',
}


def http(method, url, body=None, timeout=45.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
            return r.status, json.loads(raw or '{}'), (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode() or '{}')
        except Exception:
            payload = {'error': str(e)}
        return e.code, payload, (time.perf_counter() - t0) * 1000.0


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
            return int(pf.read_text().strip())
        time.sleep(0.005)
    raise RuntimeError(f'port file {pf} not written')


def digits(text: str) -> list[int]:
    return [int(x) for x in re.findall(r'\d+', text or '')]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=6)
    ap.add_argument('--key-file', default=str(LAB / 'profile-home/.env'))
    ap.add_argument('--timeout', type=float, default=60.0)
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    results = {'meta': {'steps': STEPS, 'step_sec': STEP_SEC, 'repeats': args.repeats,
                        'question': QUESTION, 'question2': QUESTION2, 'contract': CONTRACT,
                        'model_default': 'deepseek-v4.1-flash',
                        'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z')},
               'repeats': []}
    for rep in range(1, args.repeats + 1):
        d = WORK / f'rep-{rep}'
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        db = d / 'state.db'
        pf = d / 'core.port'
        wlog = d / 'worker.jsonl'
        core_log = open(d / 'core.log', 'wb')
        core = subprocess.Popen([sys.executable, str(HERE / 'core.py'), '--db', str(db),
                                 '--port-file', str(pf), '--llm-key-file', args.key_file],
                                stdout=core_log, stderr=subprocess.STDOUT)
        rec = {'rep': rep, 'arms': {}}
        try:
            port = wait_file(pf)
            u = f'http://127.0.0.1:{port}'
            tid = f'T-e81-r{rep}'
            code, _, _ = http('POST', u + '/task',
                              {'task_id': tid, 'total_steps': STEPS, 'status': 'queued',
                               'contract': CONTRACT})
            rec['seed_http'] = code
            w = subprocess.Popen([sys.executable, str(P7 / 'worker.py'), '--core', u, '--task', tid,
                                  '--steps', str(STEPS), '--step-sec', str(STEP_SEC),
                                  '--log', str(wlog), '--owner', f'e81-r{rep}'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            # wait for first persisted progress (mid-run)
            t_wait = time.time()
            while time.time() - t_wait < 5.0:
                _, st, _ = http('GET', u + f'/status?task_id={tid}', timeout=3)
                if st.get('known') and st.get('progress_current', 0) >= 1:
                    break
                time.sleep(0.01)
            # D: deterministic baseline probes
            D = []
            for _ in range(3):
                _, s_, ms = http('GET', u + f'/status?task_id={tid}', timeout=3)
                D.append({'ms': round(ms, 3), 'progress': s_.get('progress_current'),
                          'status': s_.get('status')})
            rec['arms']['D'] = D

            # L + C concurrently (both LLM asks, plus status probes in C thread)
            box = {}

            def do_L():
                t0 = time.time()
                st0 = {'worker_alive': w.poll() is None}
                _, s0, _ = http('GET', u + f'/status?task_id={tid}', timeout=3)
                st0['progress'] = s0.get('progress_current')
                code, r, ms = http('POST', u + '/ask', {'task_id': tid, 'question': QUESTION})
                st1 = {'worker_alive': w.poll() is None}
                _, s1, _ = http('GET', u + f'/status?task_id={tid}', timeout=3)
                st1['progress'] = s1.get('progress_current')
                box['L'] = {'http': code, 'ms': round(ms, 1), 'resp': r, 'at_send': st0, 'at_answer': st1}

            def do_C():
                tr = {}

                def probe():
                    arr = []
                    for _ in range(2):
                        _, _, ms = http('GET', u + f'/status?task_id={tid}', timeout=3)
                        arr.append(round(ms, 3))
                    tr['status_ms'] = arr

                def ask():
                    code, r, ms = http('POST', u + '/ask', {'task_id': tid, 'question': QUESTION2})
                    tr['ask'] = {'http': code, 'ms': round(ms, 1), 'resp': r}

                t1 = threading.Thread(target=probe)
                t2 = threading.Thread(target=ask)
                t1.start()
                t2.start()
                t1.join()
                t2.join()
                tr['worker_alive_at_end'] = w.poll() is None
                box['C'] = tr

            tL = threading.Thread(target=do_L)
            tC = threading.Thread(target=do_C)
            tL.start()
            time.sleep(0.05)
            tC.start()
            tL.join()
            tC.join()

            # evaluate L
            L = box.get('L') or {}
            resp = L.get('resp') or {}
            ans = resp.get('answer') or ''
            sa = resp.get('state_at_question') or {}
            nums = digits(ans)
            c0 = L.get('at_send', {}).get('progress')
            c1 = L.get('at_answer', {}).get('progress')
            L['state_at_question'] = {k: sa.get(k) for k in ('status', 'progress_current',
                                                              'progress_total', 'version')}
            L['digits'] = nums
            L['mentions_progress'] = any(n in (c0, c1) for n in nums if c0 is not None or c1 is not None)
            L['mentions_total'] = sa.get('progress_total') in nums
            L['contradiction'] = any(n > STEPS for n in nums) or (
                sa.get('progress_total') and any(n == sa['progress_total'] and c1 is not None and c1 >= STEPS and False for n in nums))
            rec['arms']['L'] = L
            C = box.get('C') or {}
            ar = (C.get('ask') or {}).get('resp') or {}
            C['ask_digits'] = digits(ar.get('answer') or '')
            C['state_at_question'] = {k: (ar.get('state_at_question') or {}).get(k) for k in
                                      ('status', 'progress_current', 'progress_total', 'version')}
            rec['arms']['C'] = C

            # N: negative control, unknown task id (no state)
            ntid = f'T-unknown-r{rep}'
            code, r, ms = http('POST', u + '/ask', {'task_id': ntid, 'question': QUESTION})
            ans_n = (r or {}).get('answer') or ''
            low = ans_n.lower()
            rec['arms']['N'] = {'http': code, 'ms': round(ms, 1), 'answer': ans_n,
                                'digits': digits(ans_n),
                                'admits_unknown': any(k in low for k in (
                                    'unbekannt', 'kein', 'keine', 'nicht bekannt', 'liegt nicht',
                                    'kein task', 'wurde nicht', 'no state', 'unknown'))}

            # let worker finish
            try:
                w.wait(timeout=30)
            except subprocess.TimeoutExpired:
                w.kill()
            _, fin, _ = http('GET', u + f'/status?task_id={tid}', timeout=3)
            _, bud, _ = http('GET', u + f'/budget?task_id={tid}', timeout=3)
            rec['worker'] = {'exit': w.returncode, 'final_status': fin.get('status'),
                             'final_progress': fin.get('progress_current'),
                             'final_version': fin.get('version'), 'budget': bud}
            rec['events_answer'] = [e for e in (http('GET', u + f'/events?task_id={tid}&after_seq=0')[1]
                                                .get('events') or []) if e.get('kind') == 'answer']
        finally:
            core.terminate()
            try:
                core.wait(timeout=5)
            except Exception:
                core.kill()
            core_log.close()
        results['repeats'].append(rec)
        print(json.dumps({'rep': rep, 'L_ms': rec['arms'].get('L', {}).get('ms'),
                          'L_mentions_progress': rec['arms'].get('L', {}).get('mentions_progress'),
                          'L_state': rec['arms'].get('L', {}).get('state_at_question'),
                          'C_ms': (rec['arms'].get('C', {}).get('ask') or {}).get('ms'),
                          'N_unknown': rec['arms'].get('N', {}).get('admits_unknown'),
                          'worker': rec.get('worker', {}).get('final_status')}, ensure_ascii=False))

    # summary
    def vals(arm, key):
        out = []
        for r in results['repeats']:
            a = r['arms'].get(arm)
            if isinstance(a, dict):
                v = a.get(key)
            else:
                v = None
            if isinstance(v, (int, float)):
                out.append(v)
        return out
    L_ms = vals('L', 'ms')
    C_ms = [((r['arms'].get('C') or {}).get('ask') or {}).get('ms') for r in results['repeats']]
    C_ms = [x for x in C_ms if isinstance(x, (int, float))]
    D_ms = [x['ms'] for r in results['repeats'] for x in r['arms'].get('D', [])]
    summary = {
        'D_ms': {'n': len(D_ms), 'p50': pct(D_ms, 50), 'p95': pct(D_ms, 95), 'max': round(max(D_ms), 3) if D_ms else None},
        'L_ms': {'n': len(L_ms), 'p50': pct(L_ms, 50), 'p95': pct(L_ms, 95), 'max': round(max(L_ms), 1) if L_ms else None},
        'C_ask_ms': {'n': len(C_ms), 'p50': pct(C_ms, 50), 'p95': pct(C_ms, 95),
                     'max': round(max(C_ms), 1) if C_ms else None},
        'L_mentions_progress': sum(1 for r in results['repeats']
                                   if r['arms'].get('L', {}).get('mentions_progress')),
        'L_mentions_total': sum(1 for r in results['repeats']
                                if r['arms'].get('L', {}).get('mentions_total')),
        'L_contradictions': sum(1 for r in results['repeats']
                                if r['arms'].get('L', {}).get('contradiction')),
        'L_worker_alive_at_answer': sum(1 for r in results['repeats']
                                        if (r['arms'].get('L', {}).get('at_answer') or {}).get('worker_alive')),
        'L_total_tokens': sum(((r['arms'].get('L', {}).get('resp') or {}).get('usage') or {}).get('total_tokens', 0)
                              for r in results['repeats']),
        'C_worker_alive_at_end': sum(1 for r in results['repeats']
                                     if r['arms'].get('C', {}).get('worker_alive_at_end')),
        'N_admits_unknown': sum(1 for r in results['repeats']
                                if r['arms'].get('N', {}).get('admits_unknown')),
        'N_digits_any': sum(1 for r in results['repeats'] if r['arms'].get('N', {}).get('digits')),
        'worker_final_ok': sum(1 for r in results['repeats']
                               if r.get('worker', {}).get('final_status') == 'done'
                               and r.get('worker', {}).get('final_progress') == STEPS),
        'repeats': args.repeats,
    }
    results['summary'] = summary
    (OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
