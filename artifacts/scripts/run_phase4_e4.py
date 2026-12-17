#!/usr/bin/env python3
"""Phase 4 E4.1: permanent provider auto-recall (off) vs memory decision gate (on)."""
import argparse, json, random, re, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer

LOG = LAB / 'profile-home/logs/agent.log'


def ytdb_counts():
    out = {}
    try:
        t = LOG.read_text(errors='replace')
        for m in re.finditer(r'YantrikDB auto-recall outcome=([a-z_]+)', t):
            out[m.group(1)] = out.get(m.group(1), 0) + 1
    except Exception:
        pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase4-e4')
    ap.add_argument('--repeats', type=int, default=2)
    ap.add_argument('--seed', type=int, default=20261216)
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--tasks-file', default='tasks/tasks_phase4_e4.json')
    ap.add_argument('--rubric-file', default='tasks/rubric_phase4_e4.json')
    ap.add_argument('--snapshot', default='phase4-common')
    a = ap.parse_args()
    root = LAB / 'results' / a.phase; root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    order = [(task, arm, rep) for task in tasks for arm in ('off', 'on') for rep in range(1, a.repeats + 1)]
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (task, arm, rep) in enumerate(order, 1):
        profile_state.restore(a.snapshot)
        c0 = ytdb_counts()
        rid = f'{a.phase}-{arm}-{task}-r{rep}'
        s = lab_runner.run_one(rid, tasks[task], 'D', root, timeout=a.timeout, before_ids=(), cache_nonce=f'p4-{task}-{arm}-{rep}',
                               memory_policy=arm, context_selection=False)
        c1 = ytdb_counts()
        delta = {k: c1.get(k, 0) - c0.get(k, 0) for k in set(c0) | set(c1) if c1.get(k, 0) - c0.get(k, 0)}
        # copy policy events if any
        ev = LAB / 'profile-home/plugin-data/lab-memory-policy/events.jsonl'
        ev_out = root / rid / 'memory-policy-events.jsonl'
        if ev.exists():
            ev_out.write_text(ev.read_text())
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        sc = scorer.score_stdout(text, rubric.get(task, {}), s.get('tool_counts'))
        rec = {'order': idx, 'task': task, 'arm': arm, 'repeat': rep, 'run_id': rid,
               'quality_ok': sc.get('quality_ok'), 'quality': sc,
               'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
               'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
               'ttfb_ms_first': s.get('ttfb_ms_first'), 'task_ttfct_ms': s.get('task_ttfct_ms'),
               'wall_s': s.get('wall_s'), 'tool_counts': s.get('tool_counts'),
               'ytdb_outcome_delta': delta, 'policy_events': ev_out.exists(), 'answer': text[:400]}
        results.append(rec)
        print('RUN', idx, '/', len(order), json.dumps({k: rec[k] for k in ('task','arm','repeat','quality_ok','model_calls','prompt_tokens','list_cost_usd','task_ttfct_ms','wall_s','ytdb_outcome_delta')}, ensure_ascii=False), flush=True)
        (root / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
