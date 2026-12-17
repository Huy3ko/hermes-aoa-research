#!/usr/bin/env python3
"""Phase 9 aggregator: four-arm Nanolize comparison from results/phase9-matrix*/results.json.

Writes results/phase9-summary.json and prints a compact table. Pure stdlib, read-only.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
SRC = [LAB / 'results/phase9-matrix/results.json', LAB / 'results/phase9-matrix-repeats/results.json']
OUT = LAB / 'results/phase9-summary.json'
ARMS = ['A', 'B', 'C', 'D']
RECOVERY_TASKS = {'resume_interrupted', 'conflicting_info', 'unexpected_tool_skill'}


def med(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), 2) if xs else None


def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), 3) if xs else None


def agg(rows):
    if not rows:
        return {}
    n = len(rows)
    return {
        'n': n,
        'success_rate': round(sum(1 for r in rows if r.get('success')) / n, 3),
        'quality_rate': round(sum(1 for r in rows if r.get('quality_ok')) / n, 3),
        'timeout_rate': round(sum(1 for r in rows if r.get('timeout')) / n, 3),
        'wall_s_median': med([r.get('wall_s') for r in rows]),
        'wall_s_mean': mean([r.get('wall_s') for r in rows]),
        'prompt_tokens_median': med([r.get('prompt_tokens') for r in rows]),
        'prompt_tokens_mean': mean([r.get('prompt_tokens') for r in rows]),
        'cached_tokens_median': med([r.get('cached_tokens') for r in rows]),
        'completion_tokens_median': med([r.get('completion_tokens') for r in rows]),
        'list_cost_usd_median': round(statistics.median([r.get('list_cost_usd') for r in rows
                                                         if isinstance(r.get('list_cost_usd'), (int, float))]), 8) if any(
            isinstance(r.get('list_cost_usd'), (int, float)) for r in rows) else None,
        'list_cost_usd_mean': mean([r.get('list_cost_usd') for r in rows]),
        'model_calls_median': med([r.get('model_calls') for r in rows]),
        'tool_msgs_median': med([(r.get('tool_profile') or {}).get('tool_msgs') for r in rows]),
        'tool_errors_mean': mean([(r.get('tool_profile') or {}).get('tool_errors') for r in rows]),
        'tool_errors_max': max([(r.get('tool_profile') or {}).get('tool_errors') or 0 for r in rows] or [0]),
        'max_consecutive_same_tool_max': max([(r.get('tool_profile') or {}).get('max_consecutive_same_tool') or 0 for r in rows] or [0]),
        'policy_blocked_total': sum((r.get('tool_profile') or {}).get('policy_blocked') or 0 for r in rows),
        'tool_error_names': sorted({k for r in rows for k in ((r.get('tool_profile') or {}).get('tool_error_names') or {})}),
    }


def main() -> int:
    rows = []
    for p in SRC:
        if p.exists():
            data = json.loads(p.read_text())
            for r in data:
                r = dict(r); r['_src'] = p.parent.name
                rows.append(r)
    if not rows:
        print('no results yet')
        return 1
    out = {'sources': [str(p) for p in SRC if p.exists()], 'total_runs': len(rows),
           'arms': {a: agg([r for r in rows if r.get('arm') == a]) for a in ARMS},
           'tasks': {}, 'by_arm_task': {}, 'recovery': {}, 'contrasts': {}}
    for t in sorted({r['task'] for r in rows}):
        out['tasks'][t] = {a: agg([r for r in rows if r['task'] == t and r['arm'] == a]) for a in ARMS}
        for a in ARMS:
            rr = [r for r in rows if r['task'] == t and r['arm'] == a]
            if rr:
                out['by_arm_task'].setdefault(a, {})[t] = {
                    'n': len(rr),
                    'success': sum(1 for r in rr if r.get('success')),
                    'quality_ok': sum(1 for r in rr if r.get('quality_ok')),
                    'prompt_tokens': median_round(rr, 'prompt_tokens'),
                    'list_cost': median_round(rr, 'list_cost_usd'),
                    'wall_s': median_round(rr, 'wall_s'),
                    'tool_errors': sum((r.get('tool_profile') or {}).get('tool_errors') or 0 for r in rr),
                }
    for a in ARMS:
        rr = [r for r in rows if r['arm'] == a and r['task'] in RECOVERY_TASKS]
        out['recovery'][a] = agg(rr)
    for (x, y) in (('A', 'B'), ('C', 'D'), ('A', 'C'), ('B', 'D')):
        ax = out['arms'].get(x, {}); ay = out['arms'].get(y, {})
        if ax and ay:
            out['contrasts'][f'{x}_vs_{y}'] = {
                'prompt_tokens_delta_median': round((ay['prompt_tokens_median'] or 0) - (ax['prompt_tokens_median'] or 0), 1),
                'prompt_tokens_ratio': round(ay['prompt_tokens_median'] / ax['prompt_tokens_median'], 3) if ax.get('prompt_tokens_median') else None,
                'cost_delta_median': round((ay['list_cost_usd_median'] or 0) - (ax['list_cost_usd_median'] or 0), 5),
                'cost_ratio': round(ay['list_cost_usd_median'] / ax['list_cost_usd_median'], 3) if ax.get('list_cost_usd_median') else None,
                'wall_ratio': round(ay['wall_s_median'] / ax['wall_s_median'], 3) if ax.get('wall_s_median') else None,
                'success_diff': round(ay['success_rate'] - ax['success_rate'], 3),
                'quality_diff': round(ay['quality_rate'] - ax['quality_rate'], 3),
            }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for a in ARMS:
        g = out['arms'][a]
        print(a, json.dumps({k: g.get(k) for k in (
            'n', 'success_rate', 'quality_rate', 'timeout_rate', 'wall_s_median', 'prompt_tokens_median',
            'list_cost_usd_median', 'model_calls_median', 'tool_errors_mean',
            'max_consecutive_same_tool_max', 'policy_blocked_total')}, ensure_ascii=False))
    print('contrasts', json.dumps(out['contrasts'], ensure_ascii=False))
    for t in out['tasks']:
        print(t, {a: (out['tasks'][t][a].get('n'), out['tasks'][t][a].get('success_rate'),
                      out['tasks'][t][a].get('quality_rate'), out['tasks'][t][a].get('prompt_tokens_median'),
                      out['tasks'][t][a].get('list_cost_usd_median')) for a in ARMS})
    return 0


def median_round(rows, key):
    xs = [r.get(key) for r in rows if isinstance(r.get(key), (int, float))]
    return round(statistics.median(xs), 5) if xs else None


if __name__ == '__main__':
    raise SystemExit(main())
