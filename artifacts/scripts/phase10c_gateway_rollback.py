#!/usr/bin/env python3
"""Phase 10c: isolated gateway rollback drill WITH a running task.

Starts a real Hermes gateway process for the lab profile (separate HERMES_HOME, no production
service) with the `api_server` platform on 127.0.0.1:8799 and the D_safe AOA environment,
submits a long `/v1/runs` task, then performs the rollback while that run is in flight:
SIGTERM gateway -> switch profile to A_ref (full router, no AOA env) -> start gateway again.
Measures time from rollback start to port-ready and to a completed baseline run, records the
in-flight run's durable status after the restart, and verifies baseline request shape (61 tools).
Restores profile snapshot/config/router and stops proxy/gateway at the end.

Result: results/phase10c-gateway-rollback.json (lab-only)
"""
from __future__ import annotations

import json
import os
import signal
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = LAB / 'profile-home'
OUTDIR = LAB / 'results/phase10c-gateway'
CAP = OUTDIR / 'capture'
CAPRUN = CAP / 'phase10c-gateway'
OUT = LAB / 'results/phase10c-gateway-rollback.json'
GW_LOG_D = OUTDIR / 'gateway-D_safe.log'
GW_LOG_A = OUTDIR / 'gateway-A_ref.log'
PORT = 8799
KEY = 'lab-gw-key-0123456789abcdef'
BASE = f'http://127.0.0.1:{PORT}'
sys.path.insert(0, str(LAB / 'scripts'))
import lab_runner, profile_state, variant_config  # noqa: E402

ARM_ENV = {
    'D_safe': {'variant': 'D', 'nano': True},
    'A_ref': {'variant': 'A', 'nano': False},
}
TASKS = {}


def now():
    return time.time()


def inject_api_platform(text: str) -> str:
    block = (f"platforms:\n  api_server:\n    enabled: true\n    extra:\n"
             f"      host: 127.0.0.1\n      port: {PORT}\n      key: {KEY}\n")
    assert "\nplatforms: {}\n" in text, 'top-level platforms: {} not found'
    return text.replace("\nplatforms: {}\n", "\n" + block, 1)


def apply_arm(arm: str):
    ac = ARM_ENV[arm]
    lab_runner.apply_variant(ac['variant'])
    p = PROFILE / 'config.yaml'
    p.write_text(inject_api_platform(p.read_text()))
    os.chmod(p, 0o600)


def gw_env(arm: str):
    e = os.environ.copy()
    ac = ARM_ENV[arm]
    common = {'LAB_VARIANT': ac['variant'], 'LAB_DELEGATION': '0', 'LAB_CHILD_AOA': '0',
              'LAB_CHILD_MINIMAL_CONTEXT': '0', 'LAB_MEMORY_PROBE_THRESHOLD': '0.1'}
    if ac['variant'] == 'D':
        common.update({'LAB_HIDE_SKILL_INDEX': '1', 'LAB_CAPABILITY_LEASE': '1',
                       'LAB_CONTEXT_SELECTION': '1', 'LAB_CONTEXT_SELECTOR_MODE': 'lexical',
                       'LAB_MEMORY_POLICY': '1', 'LAB_MEMORY_POLICY_MODE': 'adaptive',
                       'LAB_NANOLIZE': '1' if ac['nano'] else '0',
                       'LAB_NANOLIZE_N3': '0' if ac['nano'] else '1'})
    else:
        common.update({'LAB_HIDE_SKILL_INDEX': '0', 'LAB_CAPABILITY_LEASE': '0',
                       'LAB_CONTEXT_SELECTION': '0', 'LAB_CONTEXT_SELECTOR_MODE': 'lexical',
                       'LAB_MEMORY_POLICY': '0', 'LAB_MEMORY_POLICY_MODE': 'gate',
                       'LAB_NANOLIZE': '0', 'LAB_NANOLIZE_N3': '1'})
    e.update(common)
    return e


def port_open() -> bool:
    try:
        with socket.create_connection(('127.0.0.1', PORT), timeout=0.3):
            return True
    except OSError:
        return False


def start_gateway(arm: str, logpath: Path):
    log = open(logpath, 'ab')
    p = subprocess.Popen([str(LAB / 'scripts/hermes-lab'), 'gateway', 'run'],
                         env=gw_env(arm), stdout=log, stderr=subprocess.STDOUT,
                         cwd=str(LAB / 'work'), start_new_session=True)
    return p, log


def wait_port(timeout=60.0):
    t0 = now()
    while now() - t0 < timeout:
        if port_open():
            return now() - t0
        time.sleep(0.2)
    return None


def stop_gateway(p, log, grace=25.0):
    t0 = now()
    if p.poll() is not None:
        log.close()
        return {'already_dead': True, 'exit_s': 0.0, 'signal': None}
    try:
        os.kill(p.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        p.wait(timeout=grace)
        exit_s = round(now() - t0, 2); log.close()
        return {'signal': 'SIGTERM', 'exit_s': exit_s, 'graceful': True, 'rc': p.returncode}
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except Exception:
            pass
        p.wait(timeout=5); log.close()
        return {'signal': 'SIGKILL-after-timeout', 'exit_s': round(now() - t0, 2),
                'graceful': False, 'rc': p.returncode}


def http(method: str, path: str, body=None, timeout=15.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={'Authorization': 'Bearer ' + KEY,
                                          'Content-Type': 'application/json'} if data else
                                         {'Authorization': 'Bearer ' + KEY})
    t0 = now()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}'), now() - t0
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}'), now() - t0
        except Exception:
            return e.code, {'error': str(e)}, now() - t0
    except Exception as e:
        return 0, {'error': f'{type(e).__name__}: {e}'}, now() - t0


def create_run(prompt: str):
    code, body, dt = http('POST', '/v1/runs', {'input': prompt})
    rid = body.get('run_id') or body.get('id')
    return {'http': code, 'run_id': rid, 'body': {k: v for k, v in body.items() if k != 'input'},
            'latency_s': round(dt, 2)}


def get_run(rid: str):
    code, body, _ = http('GET', f'/v1/runs/{rid}')
    return code, body


def wait_run_terminal(rid: str, timeout=120.0, want_running=False):
    t0 = now(); last = None; seen_running = False
    while now() - t0 < timeout:
        code, body = get_run(rid)
        st = body.get('status') if isinstance(body, dict) else None
        last = {'http': code, 'status': st, 'owner': body.get('owner_pid') if isinstance(body, dict) else None}
        if st == 'running':
            seen_running = True
            if want_running:
                return {'seen_running': True, 'last': last, 'wait_s': round(now() - t0, 2)}
        if st in ('completed', 'failed', 'cancelled', 'interrupted'):
            return {'seen_running': seen_running, 'terminal': st, 'last': last,
                    'wait_s': round(now() - t0, 2), 'final': body}
        time.sleep(0.25)
    return {'seen_running': seen_running, 'last': last, 'timeout': True, 'wait_s': round(now() - t0, 2)}


def capture_request_count():
    return len(list(CAPRUN.glob('request-*.json')))


def shape_of(f, j):
    ts = j.get('tools') or []
    return {'file': f.name, 'mtime': round(f.stat().st_mtime, 3), 'tools': len(ts),
            'tools_json_chars': len(json.dumps(ts)),
            'sys_chars': sum(len(m.get('content') or '') for m in j.get('messages', [])
                             if m.get('role') == 'system'),
            'first_msgs': len(j.get('messages', []))}


def earliest_model_request_after(t_after: float):
    best = None
    for f in CAPRUN.glob('request-*.json'):
        try:
            mt = f.stat().st_mtime
            if mt < t_after:
                continue
            j = json.loads(f.read_text())
        except Exception:
            continue
        if isinstance(j, dict) and j.get('model') and j.get('messages'):
            if best is None or mt < best[0]:
                best = (mt, f, j)
    return shape_of(best[1], best[2]) if best else None


def main() -> int:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if CAP.exists():
        shutil.rmtree(CAP)
    # tasks
    global TASKS
    TASKS = json.loads((LAB / 'tasks/tasks_phase10b.json').read_text())
    long_prompt = TASKS['p5_engineering_rootcause']
    res = {'meta': {'port': PORT, 'profile': str(PROFILE), 'model': 'deepseek-v4.1-flash'},
           'steps': {}}
    cfg_path = PROFILE / 'config.yaml'
    router_path = PROFILE / 'skills/cognitive/skill-router/SKILL.md'
    orig_cfg = cfg_path.read_bytes() if cfg_path.exists() else None
    orig_router = router_path.read_bytes() if router_path.exists() else None
    proxy = None; gw = None; log = None
    try:
        profile_state.restore('phase4-common')
        proxy = lab_runner.start_proxy('phase10c-gateway', CAP)
        # ---- 1. start D_safe gateway ----
        apply_arm('D_safe')
        t0 = now(); gw, log = start_gateway('D_safe', GW_LOG_D); ready = wait_port(60)
        res['steps']['dsafe_start'] = {'ready_s': round(ready, 2) if ready is not None else None,
                                       'pid': gw.pid}
        if ready is None:
            res['error'] = 'D_safe gateway not ready'; return 1
        res['steps']['dsafe_start']['t_ready'] = round(t0 + ready, 3)
        # sanity: API auth + baseline request shape
        c, b, _ = http('GET', '/v1/runs/probe'); res['steps']['auth_probe'] = {'http': c}
        # ---- 2. long in-flight task ----
        r = create_run(long_prompt); res['steps']['inflight_submit'] = r
        rid = r['run_id']
        if not rid:
            res['error'] = 'no run_id'; return 1
        # wait until running and at least 1 model request captured
        t_wait = now(); started = False; st = None
        while now() - t_wait < 40:
            code, body = get_run(rid)
            st = body.get('status') if isinstance(body, dict) else None
            if st in ('running', 'started', 'queued') and capture_request_count() > 0:
                started = True; break
            if st in ('completed', 'failed', 'cancelled', 'interrupted'):
                break
            time.sleep(0.2)
        res['steps']['inflight_running'] = {'seen': started,
                                            'wait_s': round(now() - t_wait, 2),
                                            'capture_requests': capture_request_count(),
                                            'status_at_flip': st}
        ds_shape = earliest_model_request_after(res['steps']['dsafe_start'].get('t_ready', 0))
        res['steps']['dsafe_shape'] = ds_shape
        # ---- 3. rollback while in flight ----
        t_flip = now()
        stp = stop_gateway(gw, log); gw = None; log = None
        apply_arm('A_ref')
        t_start = now(); gw, log = start_gateway('A_ref', GW_LOG_A); rdy = wait_port(60)
        ready_s = round(now() - t_flip, 2) if rdy is not None else None
        t_base_start = now()
        res['steps']['rollback'] = {'stop': stp, 'baseline_ready_s': ready_s,
                                     'baseline_start_ready_s': round(rdy, 2) if rdy is not None else None,
                                     'flip_ts': t_flip}
        if rdy is None:
            res['error'] = 'baseline gateway not ready'; return 1
        # ---- 4. old run durable status after restart ----
        oc, ob = get_run(rid)
        res['steps']['inflight_after_restart'] = {
            'http': oc, 'status': ob.get('status') if isinstance(ob, dict) else None,
            'body_keys': sorted(ob.keys())[:20] if isinstance(ob, dict) else None}
        # ---- 5. baseline smoke run ----
        smoke = create_run('Antworte mit genau einem Wort: OK')
        res['steps']['baseline_smoke_submit'] = smoke
        w = wait_run_terminal(smoke['run_id'], timeout=120) if smoke.get('run_id') else {'error': 'no id'}
        res['steps']['baseline_smoke'] = {'submit': smoke.get('http'), 'status': w.get('terminal'),
                                           'wait_s': w.get('wait_s'),
                                           'answer_excerpt': str((w.get('final') or {}).get('answer') or
                                                                 (w.get('final') or {}).get('output') or '')[:120]}
        verify_s = round(now() - t_flip, 2)
        lm = earliest_model_request_after(t_base_start)
        res['steps']['baseline_request_shape'] = lm
        ds = earliest_model_request_after(res['steps']['dsafe_start'].get('t_ready', 0)) if res['steps'].get('dsafe_start') else None
        res['rollback'] = {
            'flip_to_ready_s': ready_s,
            'flip_to_baseline_completed_s': verify_s,
            'dsafe_gateway_shape': res['steps'].get('dsafe_shape'),
            'baseline_gateway_shape': lm,
            'baseline_confirmed': bool(lm and (lm.get('tools') or 0) >= 40
                                       and (lm.get('sys_chars') or 0) > 100000
                                       and (lm.get('tools_json_chars') or 0) > 90000
                                       and lm.get('tools') != (res['steps'].get('dsafe_shape') or {}).get('tools')),
            'inflight_terminal_after_restart': res['steps']['inflight_after_restart'].get('status'),
            'inflight_stop': stp,
            'old_inflight_run_id': rid,
        }
    finally:
        try:
            if gw is not None:
                stop_gateway(gw, log if log else open(os.devnull, 'w'), grace=15)
        except Exception:
            pass
        try:
            if orig_cfg is not None:
                cfg_path.write_bytes(orig_cfg); os.chmod(cfg_path, 0o600)
            if orig_router is not None:
                router_path.write_bytes(orig_router); os.chmod(router_path, 0o600)
        except Exception:
            pass
        try:
            profile_state.restore('phase4-common')
        except Exception:
            pass
        try:
            if proxy is not None:
                lab_runner._stop_proxy(proxy)
        except Exception:
            pass
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res.get('rollback', res), indent=1, ensure_ascii=False)[:1500])
    return 0 if res.get('rollback', {}).get('baseline_confirmed') else 1


if __name__ == '__main__':
    raise SystemExit(main())
