#!/usr/bin/env python3
"""Phase 6: integrated AOA candidate (D + context selection + adaptive memory) vs unmodified Hermes control (A)."""
import argparse, json, random, shutil, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase6-pilot')
    ap.add_argument('--repeats', type=int, default=1)
    ap.add_argument('--seed', type=int, default=20261216)
    ap.add_argument('--timeout', type=int, default=420)
    ap.add_argument('--tasks-file', default='tasks/tasks.json')
    ap.add_argument('--rubric-file', default='tasks/rubric.json')
    ap.add_argument('--snapshot', default='phase4-common')
    ap.add_argument('--arms', default='control,candidate')
    ap.add_argument('--tasks', default='')
    ap.add_argument('--config-override', default='config_base.before-phase5.yaml')
    a = ap.parse_args()
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    arms = [x.strip() for x in a.arms.split(',') if x.strip()]
    names = [x.strip() for x in a.tasks.split(',') if x.strip()] or list(tasks)
    order = [(t, arm, rep) for t in names for arm in arms for rep in range(1, a.repeats + 1)]
    arm_cfg = {
        'control': {'variant': 'A', 'ctx': False, 'mem': 'off'},
        'lease': {'variant': 'D', 'ctx': False, 'mem': 'off'},
        'lease_context': {'variant': 'D', 'ctx': True, 'mem': 'off'},
        'lease_memory': {'variant': 'D', 'ctx': False, 'mem': 'adaptive'},
        'candidate': {'variant': 'D', 'ctx': True, 'mem': 'adaptive'},
    }
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (task, arm, rep) in enumerate(order, 1):
        profile_state.restore(a.snapshot)
        if arm not in arm_cfg:
            raise SystemExit(f'unknown arm {arm}')
        ac = arm_cfg[arm]
        rid = f'{a.phase}-{arm}-{task}-r{rep}'
        s = lab_runner.run_one(
            rid, tasks[task], ac['variant'], root, timeout=a.timeout,
            cache_nonce=f'p6-{task}-{arm}',
            context_selection=ac['ctx'],
            memory_policy=ac['mem'],
            delegation=False, child_aoa=False,
            config_override=a.config_override,
        )
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        sc = scorer.score_stdout(text, rubric.get(task, {}), s.get('tool_counts'))
        rec = {
            'order': idx, 'task': task, 'arm': arm, 'repeat': rep, 'run_id': rid,
            'cache_mode': 'cold_attempt' if rep == 1 else 'warm_attempt',
            'quality_ok': sc.get('quality_ok'), 'quality': sc,
            'wall_s': s.get('wall_s'), 'timeout': s.get('timeout'),
            'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
            'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
            'parent_model_calls': s.get('parent_model_calls'),
            'parent_prompt_tokens': s.get('parent_prompt_tokens'),
            'parent_list_cost_usd': s.get('parent_list_cost_usd'),
            'child_model_calls': s.get('child_model_calls'),
            'child_prompt_tokens': s.get('child_prompt_tokens'),
            'child_list_cost_usd': s.get('child_list_cost_usd'),
            'task_ttfct_ms': s.get('task_ttfct_ms'),
            'tool_counts': s.get('tool_counts'),
            'answer_excerpt': text[:400],
        }
        results.append(rec)
        (root / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print('RUN', idx, '/', len(order), json.dumps({k: rec[k] for k in (
            'task', 'arm', 'quality_ok', 'model_calls', 'prompt_tokens',
            'list_cost_usd', 'wall_s')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
