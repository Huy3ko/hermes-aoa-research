#!/usr/bin/env python3
"""Run a multi-turn task in one resumed lab session (for lease/lifecycle tests)."""
import argparse, json, os, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner


def session_ids():
    c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
    ids = [r[0] for r in c.execute('select id from sessions')]
    c.close()
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase2-multiturn')
    ap.add_argument('--variant', default='D')
    ap.add_argument('--name', default='lease')
    ap.add_argument('--turns-file', required=True)
    ap.add_argument('--snapshot', default='phase0-common')
    ap.add_argument('--nonce', default='')
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args()
    turns = json.loads((LAB / a.turns_file).read_text())
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    profile_state.restore(a.snapshot)
    before = session_ids()
    sid = None
    out = []
    for i, prompt in enumerate(turns, 1):
        run_id = f"{a.phase}-{a.variant}-{a.name}-t{i}"
        summary = lab_runner.run_one(run_id, prompt, a.variant, root, timeout=a.timeout,
                                     before_ids=before if sid is None else (), cache_nonce=a.nonce,
                                     resume_sid=sid)
        if sid is None:
            # find new session id; run_one records newest not in before
            sid = summary.get('session_id')
        out.append({'turn': i, 'run_id': run_id, 'session_id': sid, **{k: summary.get(k) for k in
                    ('rc', 'wall_s', 'model_calls', 'prompt_tokens', 'cached_tokens', 'list_cost_usd',
                     'ttfb_ms_first', 'ttfct_ms_first', 'tool_counts', 'request_bytes_first')}})
        print(json.dumps(out[-1], ensure_ascii=False), flush=True)
    (root / f'{a.name}-summary.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
