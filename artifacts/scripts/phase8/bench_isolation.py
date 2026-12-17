#!/usr/bin/env python3
"""Phase 8 E8.2a bench: security isolation of Core vs Worker on this host.

Arms (per repeat):
  U0  same-uid worker (1001, Phase-7 baseline)                       -> done
  U1  worker under a different kernel uid (Helper, 1006) via lab-helper:
      direct read of the core state file -> denied; write core dir -> denied;
      signal core -> denied; task completes via HTTP                       -> done
  U2  worker in mount+user namespace (unshare -Ur -m), core state dir hidden by tmpfs:
      path hidden inside ns, task completes via HTTP (same network ns)     -> done
Plus overhead: `lab-helper true` wall time, local `true`, and host capability facts.

Lab-only. Results: results/phase8-isolation/results.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
HERE = LAB / 'scripts/phase8'
P7 = LAB / 'scripts/phase7'
SHARED_WORKER = '<SHARED_DIR>'
WORK = LAB / 'work/phase8-isolation'
OUT = LAB / 'results/phase8-isolation'
STEPS = 6
STEP = 0.25


def http(method, url, body=None, timeout=5.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {'error': str(e)}
    except Exception as e:
        return 0, {'error': f'{type(e).__name__}: {e}'}


def wait_file(pf: Path, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pf.exists() and pf.read_text().strip():
            return int(pf.read_text().strip())
        time.sleep(0.005)
    raise RuntimeError('port file not written')


def start_core(d: Path):
    db = d / 'core/state.db'
    db.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(db.parent, 0o700)
    pf = d / 'core.port'
    log = open(d / 'core.log', 'wb')
    p = subprocess.Popen([sys.executable, str(HERE / 'core.py'), '--db', str(db),
                          '--port-file', str(pf)],
                         stdout=log, stderr=subprocess.STDOUT)
    port = wait_file(pf)
    return p, f'http://127.0.0.1:{port}', log, db


def wait_done(u, tid, timeout=40.0):
    t0 = time.time()
    st = {}
    while time.time() - t0 < timeout:
        _, st = http('GET', u + f'/status?task_id={tid}')
        if st.get('status') in ('done', 'failed', 'aborted'):
            return st
        time.sleep(0.05)
    return st


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=3)
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    res = {'meta': {'repeats': args.repeats, 'steps': STEPS, 'step_sec': STEP,
                    'worker_shared_path': SHARED_WORKER},
           'host': {}, 'overhead': {}, 'U0': [], 'U1': [], 'U2': []}

    # host capability facts
    try:
        res['host']['uid'] = os.getuid()
        subuid = [l.strip() for l in open('/etc/subuid') if l.startswith('owner-user:')]
        res['host']['subuid'] = subuid[0] if subuid else None
        res['host']['newuidmap_present'] = Path('/usr/bin/newuidmap').exists()
        r = subprocess.run(['unshare', '--user', '--map-root-user', 'true'], capture_output=True)
        res['host']['unshare_user_ok'] = r.returncode == 0
        r = subprocess.run(['unshare', '-Ur', '-m', 'true'], capture_output=True)
        res['host']['unshare_user_mount_ok'] = r.returncode == 0
        r = subprocess.run(['lab-helper', 'id', '-u'], capture_output=True, text=True, timeout=30)
        res['host']['helper_uid'] = (r.stdout or '').strip()
    except Exception as e:
        res['host']['error'] = f'{type(e).__name__}: {e}'

    # helper spawn overhead
    over = {'helper_true_ms': [], 'local_true_ms': []}
    for _ in range(3):
        t0 = time.perf_counter()
        subprocess.run(['lab-helper', 'true'], timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        over['helper_true_ms'].append(round((time.perf_counter() - t0) * 1000.0, 1))
        t0 = time.perf_counter()
        subprocess.run(['true'])
        over['local_true_ms'].append(round((time.perf_counter() - t0) * 1000.0, 1))
    res['overhead'] = over

    for rep in range(1, args.repeats + 1):
        # ---------- U0 baseline ----------
        d = WORK / f'U0-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, clog, db = start_core(d)
        try:
            tid = f'T-u0-{rep}'
            http('POST', u + '/task', {'task_id': tid, 'total_steps': STEPS})
            t0 = time.time()
            w = subprocess.Popen([sys.executable, str(P7 / 'worker.py'), '--core', u, '--task', tid,
                                  '--steps', str(STEPS), '--step-sec', str(STEP),
                                  '--log', str(d / 'w.jsonl'), '--owner', f'u0-{rep}'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            w.wait(timeout=40)
            st = wait_done(u, tid)
            res['U0'].append({'rep': rep, 'wall_s': round(time.time() - t0, 3),
                              'final_status': st.get('status'), 'final_progress': st.get('progress_current')})
        finally:
            core.terminate(); core.wait(timeout=5); clog.close()

        # ---------- U1 different uid (helper 1006) ----------
        d = WORK / f'U1-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, clog, db = start_core(d)
        rec = {'rep': rep}
        try:
            tid = f'T-u1-{rep}'
            http('POST', u + '/task', {'task_id': tid, 'total_steps': STEPS})
            for p in db.parent.glob('state.db*'):
                os.chmod(p, 0o600)
            # direct access attempts as helper (1006)
            code_read = "import sys\ntry:\n  open(sys.argv[1],'rb').read(4)\n  print('READ_OK')\nexcept Exception as e:\n  print(type(e).__name__, e)"
            r = subprocess.run(['lab-helper', 'python3', '-c', code_read, str(db)],
                               capture_output=True, text=True, timeout=30)
            rec['helper_read_db'] = (r.stdout or r.stderr).strip()[:200]
            r = subprocess.run(['lab-helper', 'python3', '-c',
                                "import sys\ntry:\n  open(sys.argv[1]+'/x','w').write('x')\n  print('WRITE_OK')\nexcept Exception as e:\n  print(type(e).__name__, e)",
                                str(db.parent)], capture_output=True, text=True, timeout=30)
            rec['helper_write_core_dir'] = (r.stdout or r.stderr).strip()[:200]
            r = subprocess.run(['lab-helper', 'sh', '-c', f'kill -0 {core.pid} 2>&1; echo rc=$?'],
                               capture_output=True, text=True, timeout=30)
            rec['helper_signal_core'] = (r.stdout or r.stderr).strip().replace('\n', ' ')[:200]
            # worker under different uid
            t0 = time.time()
            wlog = f'/tmp/p8-u1-w{rep}-{int(time.time())}.jsonl'
            w = subprocess.Popen(['lab-helper', 'python3', SHARED_WORKER, '--core', u, '--task', tid,
                                  '--steps', str(STEPS), '--step-sec', str(STEP),
                                  '--log', wlog, '--owner', f'u1-{rep}'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            w.wait(timeout=60)
            st = wait_done(u, tid)
            rec.update({'worker_exit': w.returncode, 'wall_s': round(time.time() - t0, 3),
                        'final_status': st.get('status'), 'final_progress': st.get('progress_current')})
        finally:
            core.terminate(); core.wait(timeout=5); clog.close()
        res['U1'].append(rec)

        # ---------- U2 userns+mountns worker (state dir hidden by tmpfs) ----------
        d = WORK / f'U2-{rep}'
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        core, u, clog, db = start_core(d)
        rec = {'rep': rep}
        try:
            tid = f'T-u2-{rep}'
            http('POST', u + '/task', {'task_id': tid, 'total_steps': STEPS})
            # visibility check inside namespace: tmpfs over the core dir hides state.db
            probe = ("mount -t tmpfs tmpfs '%s' && (ls '%s' | wc -l) && "
                     "(cat '%s/state.db' 2>&1 || echo CAT_FAILED)") % (db.parent, db.parent, db.parent)
            r = subprocess.run(['unshare', '-Ur', '-m', 'sh', '-c', probe],
                               capture_output=True, text=True, timeout=30)
            rec['ns_probe'] = (r.stdout or r.stderr).strip().replace('\n', ' | ')[:240]
            # worker in userns+mountns with state dir hidden; HTTP loopback stays reachable (same netns)
            wlog = d / 'w.jsonl'
            cmd = ("mount -t tmpfs tmpfs '%s' && python3 %s --core %s --task %s --steps %d --step-sec %s "
                   "--log %s --owner u2-%d") % (db.parent, SHARED_WORKER, u, tid, STEPS, STEP, wlog, rep)
            t0 = time.time()
            w = subprocess.Popen(['unshare', '-Ur', '-m', 'sh', '-c', cmd],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            w.wait(timeout=60)
            st = wait_done(u, tid)
            # signal probe from inside userns (same kernel uid -> expected allowed = boundary)
            r = subprocess.run(['unshare', '-Ur', 'sh', '-c', f'kill -0 {core.pid} 2>&1; echo rc=$?'],
                               capture_output=True, text=True, timeout=30)
            rec['ns_signal_core'] = (r.stdout or r.stderr).strip().replace('\n', ' ')[:200]
            rec.update({'worker_exit': w.returncode, 'wall_s': round(time.time() - t0, 3),
                        'final_status': st.get('status'), 'final_progress': st.get('progress_current')})
        finally:
            core.terminate(); core.wait(timeout=5); clog.close()
        res['U2'].append(rec)

    def ok(seq):
        return sum(1 for x in seq if x.get('final_status') == 'done' and x.get('final_progress') == STEPS)
    res['summary'] = {
        'U0_done': ok(res['U0']), 'U1_done': ok(res['U1']), 'U2_done': ok(res['U2']),
        'U1_helper_read_denied': sum(1 for x in res['U1'] if 'PermissionError' in x.get('helper_read_db', '')),
        'U1_helper_write_denied': sum(1 for x in res['U1'] if 'PermissionError' in x.get('helper_write_core_dir', '')),
        'U1_helper_signal_denied': sum(1 for x in res['U1'] if 'not permitted' in x.get('helper_signal_core', '').lower()),
        'U2_ns_probe_hidden': sum(1 for x in res['U2'] if 'CAT_FAILED' in x.get('ns_probe', '')),
        'U2_ns_signal_rc': [x.get('ns_signal_core', '').split('rc=')[-1][:3] for x in res['U2']],
        'helper_true_ms_p50': sorted(over['helper_true_ms'])[len(over['helper_true_ms']) // 2],
        'local_true_ms_p50': sorted(over['local_true_ms'])[len(over['local_true_ms']) // 2],
        'repeats': args.repeats,
    }
    (OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res['summary'], ensure_ascii=False, indent=1))
    print('host:', json.dumps(res['host'], ensure_ascii=False)[:400])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
