#!/usr/bin/env python3
"""Phase 8 E8.3 bench: task-scoped LLM budget enforcement + controlled resume.

A) budget: contract {llm_asks: 2} -> two /ask 200, third -> 429 budget_exhausted:llm_asks;
   a second task with {llm_tokens: <small>} -> first ask allowed (pre-check), next -> 429 llm_tokens.
B) core killed (SIGKILL) mid-run -> restart same db -> worker continues, final done; idempotent
   action still once; /ask during downtime fails at client, after restart not double-charged.
C) worker killed mid-run -> new worker --resume after stale_after takes over from persisted step.

Results: results/phase8-resume/results.json  (lab-only)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
HERE = LAB / 'scripts/phase8'
P7 = LAB / 'scripts/phase7'
WORK = LAB / 'work/phase8-resume'
OUT = LAB / 'results/phase8-resume'
KEY = str(LAB / 'profile-home/.env')
Q = 'Wie ist der aktuelle Stand des Tasks? Antworte in einem Satz.'


def http(method, url, body=None, timeout=45.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}'), (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        try:
            pl = json.loads(e.read().decode() or '{}')
        except Exception:
            pl = {'error': str(e)}
        return e.code, pl, (time.perf_counter() - t0) * 1000.0
    except Exception as e:
        return 0, {'error': f'{type(e).__name__}: {e}'}, (time.perf_counter() - t0) * 1000.0


def wait_file(pf: Path, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pf.exists() and pf.read_text().strip():
            return int(pf.read_text().strip())
        time.sleep(0.005)
    raise RuntimeError('port file not written')


def start_core(d: Path, name='core', port=None):
    db = d / 'state.db'
    pf = d / f'{name}.port'
    for f in (pf,):
        if f.exists():
            f.unlink()
    log = open(d / f'{name}.log', 'wb')
    extra = ['--port', str(port)] if port else []
    p = subprocess.Popen([sys.executable, str(HERE / 'core.py'), '--db', str(db),
                          '--port-file', str(pf), '--llm-key-file', KEY, '--stale-after', '1.0'] + extra,
                         stdout=log, stderr=subprocess.STDOUT)
    port = wait_file(pf)
    return p, f'http://127.0.0.1:{port}', log


def start_worker(u, tid, steps, step_sec, log, owner, resume=False):
    cmd = [sys.executable, str(P7 / 'worker.py'), '--core', u, '--task', tid,
           '--steps', str(steps), '--step-sec', str(step_sec), '--log', str(log), '--owner', owner]
    if resume:
        cmd.append('--resume')
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_progress(u, tid, n, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        _, st, _ = http('GET', u + f'/status?task_id={tid}', timeout=2)
        if st.get('known') and st.get('progress_current', 0) >= n:
            return st
        time.sleep(0.01)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=3)
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    res = {'meta': {'repeats': args.repeats, 'stale_after': 1.0}, 'A_budget': [], 'B_core_kill': [], 'C_worker_resume': []}

    for rep in range(1, args.repeats + 1):
        # ---------- A: budget ----------
        d = WORK / f'A-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, log = start_core(d)
        try:
            t1 = f'T-budget-asks-{rep}'
            http('POST', u + '/task', {'task_id': t1, 'total_steps': 4,
                                       'contract': {'goal': 'Budgettest asks',
                                                    'budget': {'llm_asks': 2, 'llm_tokens': 40000}}})
            codes = []
            for i in range(3):
                c, r, ms = http('POST', u + '/ask', {'task_id': t1, 'question': f'{Q} (#{i+1})'})
                codes.append({'http': c, 'error': r.get('error'), 'ms': round(ms, 1),
                              'tokens': (r.get('usage') or {}).get('total_tokens')})
            _, bud1, _ = http('GET', u + f'/budget?task_id={t1}')
            t2 = f'T-budget-tokens-{rep}'
            http('POST', u + '/task', {'task_id': t2, 'total_steps': 4,
                                       'contract': {'goal': 'Budgettest tokens',
                                                    'budget': {'llm_asks': 10, 'llm_tokens': 60}}})
            tk = []
            for i in range(2):
                c, r, ms = http('POST', u + '/ask', {'task_id': t2, 'question': f'{Q} (t#{i+1})'})
                tk.append({'http': c, 'error': r.get('error'), 'which': r.get('which'),
                           'tokens': (r.get('usage') or {}).get('total_tokens')})
            _, bud2, _ = http('GET', u + f'/budget?task_id={t2}')
            res['A_budget'].append({'rep': rep, 'asks': codes, 'budget_after_asks': bud1,
                                    'tokens': tk, 'budget_after_tokens': bud2})
        finally:
            core.terminate(); core.wait(timeout=5); log.close()

        # ---------- B: core SIGKILL mid-run, restart same db ----------
        d = WORK / f'B-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, log = start_core(d)
        wlog = d / 'worker.jsonl'
        tid = f'T-corekill-{rep}'
        http('POST', u + '/task', {'task_id': tid, 'total_steps': 12,
                                   'contract': {'goal': 'Core-Kill Resume',
                                                'budget': {'llm_asks': 5, 'llm_tokens': 40000}}})
        w = start_worker(u, tid, 12, 0.25, wlog, f'e83b-r{rep}')
        rec = {'rep': rep}
        try:
            st = wait_progress(u, tid, 2)
            _, b0, _ = http('GET', u + f'/budget?task_id={tid}')
            # one logged ask before kill (counts against budget)
            c_first, r_first, _ = http('POST', u + '/ask', {'task_id': tid, 'question': Q})
            old_port = int(u.rsplit(':', 1)[1])
            t_kill = time.time()
            core.send_signal(signal.SIGKILL)
            core.wait(timeout=5)
            rec['killed_at_progress'] = (st or {}).get('progress_current')
            # ask during downtime -> connection error (client-side)
            c_down, r_down, ms_down = http('POST', u + '/ask', {'task_id': tid, 'question': Q}, timeout=3)
            rec['ask_during_down'] = {'http': c_down, 'error': r_down.get('error')}
            t_restart0 = time.time()
            core, u, log2 = start_core(d, name='core2', port=old_port)
            rec['restart_ready_ms'] = round((time.time() - t_restart0) * 1000.0, 1)
            rec['downtime_ms'] = round((time.time() - t_kill) * 1000.0, 1)
            try:
                w.wait(timeout=40)
            except subprocess.TimeoutExpired:
                w.kill()
            _, fin, _ = http('GET', u + f'/status?task_id={tid}')
            _, acts, _ = http('GET', u + f'/actions?task_id={tid}')
            _, b1, _ = http('GET', u + f'/budget?task_id={tid}')
            c_after, r_after, _ = http('POST', u + '/ask', {'task_id': tid, 'question': Q})
            rec.update({'first_ask': c_first, 'worker_exit': w.returncode,
                        'final_status': fin.get('status'), 'final_progress': fin.get('progress_current'),
                        'action_count': (acts or {}).get('count'),
                        'budget_used_before': (b0 or {}).get('used'),
                        'budget_used_after': (b1 or {}).get('used'),
                        'ask_after_restart': c_after, 'final_version': fin.get('version')})
        finally:
            try:
                core.terminate(); core.wait(timeout=5)
            except Exception:
                core.kill()
            log.close()
            try: log2.close()
            except Exception: pass
        res['B_core_kill'].append(rec)

        # ---------- C: worker SIGKILL, new worker --resume ----------
        d = WORK / f'C-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, log = start_core(d)
        tid = f'T-wresume-{rep}'
        http('POST', u + '/task', {'task_id': tid, 'total_steps': 12, 'contract': {'goal': 'Worker-Resume'}})
        w1log = d / 'w1.jsonl'; w2log = d / 'w2.jsonl'
        rec = {'rep': rep}
        try:
            w = start_worker(u, tid, 12, 0.25, w1log, f'e83c-r{rep}')
            st = wait_progress(u, tid, 3)
            rec['killed_at_progress'] = (st or {}).get('progress_current')
            w.kill(); w.wait(timeout=5)
            time.sleep(1.2)  # stale_after=1.0 -> owner takeover allowed
            w2 = start_worker(u, tid, 12, 0.25, w2log, f'e83c-r{rep}-w2', resume=True)
            try:
                w2.wait(timeout=40)
            except subprocess.TimeoutExpired:
                w2.kill()
            _, fin, _ = http('GET', u + f'/status?task_id={tid}')
            _, acts, _ = http('GET', u + f'/actions?task_id={tid}')
            # first step the resumed worker executed from its log
            first_steps = []
            if w2log.exists():
                for line in w2log.read_text().splitlines():
                    try:
                        e = json.loads(line)
                    except Exception:
                        continue
                    if e.get('kind') == 'step_done':
                        first_steps.append(e.get('step'))
            rec.update({'worker2_exit': w2.returncode, 'final_status': fin.get('status'),
                        'final_progress': fin.get('progress_current'),
                        'worker2_first_steps': first_steps[:3],
                        'step2_restarted': (2 in first_steps[:2]),
                        'action_count': (acts or {}).get('count'),
                        'action_dup_writes': [json.loads(l).get('duplicate') for l in
                                              (w2log.read_text().splitlines() if w2log.exists() else [])
                                              if '"kind": "action"' in l]})
        finally:
            try:
                core.terminate(); core.wait(timeout=5)
            except Exception:
                core.kill()
            log.close()
        res['C_worker_resume'].append(rec)

    # summary
    def cnt(seq, f):
        return sum(1 for x in seq if f(x))
    s = {
        'A_asks_200x2_429x1': cnt(res['A_budget'], lambda r: [a['http'] for a in r['asks']] == [200, 200, 429]
                                  and r['asks'][2].get('error') == 'budget_exhausted'),
        'A_token_budget_refusal': cnt(res['A_budget'], lambda r: [a['http'] for a in r['tokens']] == [200, 429]
                                      and r['tokens'][1].get('which') == 'llm_tokens'),
        'B_final_done_all_steps': cnt(res['B_core_kill'], lambda r: r.get('final_status') == 'done'
                                      and r.get('final_progress') == 12),
        'B_action_once': cnt(res['B_core_kill'], lambda r: r.get('action_count') == 1),
        'B_ask_down_failed': cnt(res['B_core_kill'], lambda r: r.get('ask_during_down', {}).get('http') == 0),
        'B_budget_not_double_charged': cnt(res['B_core_kill'], lambda r: (r.get('budget_used_after') or {})
                                           .get('llm_asks_used') == 1 and r.get('ask_after_restart') == 200),
        'C_final_done_all_steps': cnt(res['C_worker_resume'], lambda r: r.get('final_status') == 'done'
                                      and r.get('final_progress') == 12),
        'C_no_step_restart': cnt(res['C_worker_resume'], lambda r: r.get('step2_restarted') is False),
        'C_action_once': cnt(res['C_worker_resume'], lambda r: r.get('action_count') == 1),
        'repeats': args.repeats,
    }
    res['summary'] = s
    (OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(s, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
