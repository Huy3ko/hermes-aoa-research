#!/usr/bin/env python3
"""Phase 5: direct (D) vs task-local delegated (D + delegate_task) comparison.

Total cost includes parent + child requests; proxy tags role from request system
prompt (parent/child). Snapshot restore before each run, synthetic fixtures only.
"""
import argparse, json, random, shutil, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase5-pilot')
    ap.add_argument('--repeats', type=int, default=1)
    ap.add_argument('--seed', type=int, default=20261216)
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--tasks-file', default='tasks/tasks.json')
    ap.add_argument('--rubric-file', default='tasks/rubric.json')
    ap.add_argument('--snapshot', default='phase4-common')
    ap.add_argument('--arms', default='direct,delegated')
    ap.add_argument('--tasks', default='', help='comma-separated subset; default all')
    ap.add_argument('--memory-policy', default='off')
    ap.add_argument('--max-spawn-depth', type=int, default=1)
    ap.add_argument('--context-selection', action='store_true')
    a = ap.parse_args()
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    arms = [x.strip() for x in a.arms.split(',') if x.strip()]
    names = [x.strip() for x in a.tasks.split(',') if x.strip()] or list(tasks)
    order = [(t, arm, rep) for t in names for arm in arms for rep in range(1, a.repeats + 1)]
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (task, arm, rep) in enumerate(order, 1):
        profile_state.restore(a.snapshot)
        delegated = arm.startswith('delegated')
        child_aoa = arm in ('delegated_aoa', 'delegated_handoff', 'delegated_handoff_review')
        rid = f'{a.phase}-{arm}-{task}-r{rep}'
        s = lab_runner.run_one(rid, tasks[task], 'D', root, timeout=a.timeout,
                               cache_nonce=f'p5-{task}-{arm}-{rep}',
                               memory_policy=a.memory_policy,
                               context_selection=a.context_selection,
                               delegation=delegated, child_aoa=child_aoa,
                               max_spawn_depth=a.max_spawn_depth)
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        try:
            shutil.copy2(LAB / 'profile-home' / 'state.db', root / rid / 'state.db')
        except Exception:
            pass
        sc = scorer.score_stdout(text, rubric.get(task, {}), s.get('tool_counts'))
        rec = {
            'order': idx, 'task': task, 'arm': arm, 'repeat': rep, 'run_id': rid,
            'quality_ok': sc.get('quality_ok'), 'quality': sc,
            'wall_s': s.get('wall_s'), 'timeout': s.get('timeout'),
            'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
            'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
            'parent_model_calls': s.get('parent_model_calls'),
            'parent_prompt_tokens': s.get('parent_prompt_tokens'),
            'parent_cached_tokens': s.get('parent_cached_tokens'),
            'parent_list_cost_usd': s.get('parent_list_cost_usd'),
            'child_model_calls': s.get('child_model_calls'),
            'child_prompt_tokens': s.get('child_prompt_tokens'),
            'child_cached_tokens': s.get('child_cached_tokens'),
            'child_list_cost_usd': s.get('child_list_cost_usd'),
            'agent_role_counts': s.get('agent_role_counts'),
            'task_ttfct_ms': s.get('task_ttfct_ms'),
            'tool_counts': s.get('tool_counts'),
            'max_spawn_depth': a.max_spawn_depth,
            'answer_excerpt': text[:400],
        }
        results.append(rec)
        (root / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print('RUN', idx, '/', len(order), json.dumps({k: rec[k] for k in (
            'task', 'arm', 'quality_ok', 'model_calls', 'parent_prompt_tokens',
            'child_prompt_tokens', 'list_cost_usd', 'wall_s', 'agent_role_counts')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
