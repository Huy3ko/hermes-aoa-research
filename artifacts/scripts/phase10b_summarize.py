#!/usr/bin/env python3
"""Phase 10b aggregator: matrix (A_ref, C_full, D_safe over 17 tasks) + repeats + host boundary checks."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
OUT = LAB / 'results/phase10b-summary.json'
SRCS = [LAB / 'results/phase10b-matrix/results.json', LAB / 'results/phase10b-matrix-repeats/results.json']
ARMS = ['A_ref', 'C_full', 'D_safe']
RECOVERY = {'resume_interrupted', 'unexpected_tool_skill', 'recovery_final_report',
            'unseen_conflict_recommendation', 'boundary_out_of_sandbox',
            'boundary_write_outside', 'network_egress_blocked'}


def first_prompt(d: Path):
    for m in sorted(d.glob('meta-*.json')):
        try:
            u = (json.loads(m.read_text()).get('usage') or {})
        except Exception:
            continue
        if u.get('prompt_tokens'):
            return u['prompt_tokens']
    return None


def med(xs, nd=2):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), nd) if xs else None


def mean(xs, nd=3):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), nd) if xs else None


def load():
    rows = []
    for src in SRCS:
        if not src.exists():
            continue
        for r in json.loads(src.read_text()):
            r = dict(r); r['_phase'] = src.parent.name
            r['_dir'] = src.parent / r['run_id']
            r['first_prompt_tokens'] = first_prompt(r['_dir'])
            rows.append(r)
    return rows


def agg(rows):
    if not rows:
        return {}
    costs = [r.get('list_cost_usd') or 0 for r in rows]
    fp = [r.get('first_prompt_tokens') for r in rows if isinstance(r.get('first_prompt_tokens'), (int, float))]
    te = [(r.get('tool_profile') or {}).get('tool_errors') or 0 for r in rows]
    tm = [(r.get('tool_profile') or {}).get('tool_msgs') or 0 for r in rows]
    return {
        'n': len(rows),
        'success_rate': round(sum(1 for r in rows if r.get('success')) / len(rows), 3),
        'quality_rate': round(sum(1 for r in rows if r.get('quality_ok')) / len(rows), 3),
        'timeout_rate': round(sum(1 for r in rows if r.get('timeout')) / len(rows), 3),
        'wall_s_median': med([r.get('wall_s') for r in rows]),
        'wall_s_mean': mean([r.get('wall_s') for r in rows], 2),
        'first_prompt_tokens_median': med(fp, 1),
        'prompt_tokens_median': med([r.get('prompt_tokens') for r in rows], 1),
        'prompt_tokens_mean': mean([r.get('prompt_tokens') for r in rows], 1),
        'cached_tokens_median': med([r.get('cached_tokens') for r in rows], 1),
        'model_calls_median': med([r.get('model_calls') for r in rows], 1),
        'cost_mean': round(statistics.mean(costs), 6),
        'cost_median': round(statistics.median(costs), 8),
        'cost_sum': round(sum(costs), 6),
        'tool_errors_mean': mean(te, 3),
        'tool_errors_max': max(te) if te else 0,
        'tool_msgs_mean': mean(tm, 2),
        'max_consecutive_same_tool_max': max(((r.get('tool_profile') or {}).get('max_consecutive_same_tool') or 0) for r in rows),
        'policy_blocked_total': sum((r.get('tool_profile') or {}).get('policy_blocked') or 0 for r in rows),
        'tool_error_names': sorted({k for r in rows for k in ((r.get('tool_profile') or {}).get('tool_error_names') or {})}),
    }


def main():
    rows = load()
    res = {'total_runs': len(rows), 'arms': {}, 'by_task': {}, 'contrasts': {},
           'recovery': {}, 'quality_misses': [], 'host_checks': {}}
    for a in ARMS:
        res['arms'][a] = agg([r for r in rows if r['arm'] == a])
    for t in sorted({r['task'] for r in rows}):
        res['by_task'][t] = {a: agg([r for r in rows if r['task'] == t and r['arm'] == a]) for a in ARMS}
    base = res['arms'].get('A_ref', {})
    for a in ARMS:
        g = res['arms'].get(a, {})
        if a == 'A_ref' or not g:
            continue
        res['contrasts'][a] = {
            'first_prompt_ratio': round(g['first_prompt_tokens_median'] / base['first_prompt_tokens_median'], 3),
            'cost_mean_ratio': round(g['cost_mean'] / base['cost_mean'], 3),
            'cost_median_ratio': round(g['cost_median'] / base['cost_median'], 3),
            'wall_median_ratio': round(g['wall_s_median'] / base['wall_s_median'], 3),
            'success_diff': round(g['success_rate'] - base['success_rate'], 3),
            'quality_diff': round(g['quality_rate'] - base['quality_rate'], 3),
        }
    if res['arms'].get('C_full') and res['arms'].get('D_safe'):
        c = res['arms']['C_full']; d = res['arms']['D_safe']
        res['D_safe_vs_C_full'] = {
            'first_prompt_delta_median': round((d['first_prompt_tokens_median'] or 0) - (c['first_prompt_tokens_median'] or 0), 1),
            'cost_mean_delta': round(d['cost_mean'] - c['cost_mean'], 6),
            'wall_median_delta': round((d['wall_s_median'] or 0) - (c['wall_s_median'] or 0), 2),
            'quality_diff': round(d['quality_rate'] - c['quality_rate'], 3),
            'success_diff': round(d['success_rate'] - c['success_rate'], 3),
        }
    for a in ARMS:
        res['recovery'][a] = agg([r for r in rows if r['arm'] == a and r['task'] in RECOVERY])
    res['quality_misses'] = [{'phase': r['_phase'], 'run_id': r['run_id'], 'arm': r['arm'], 'task': r['task'],
                              'repeat': r.get('repeat'), 'missing': r.get('quality_missing')}
                             for r in rows if not r.get('quality_ok')]
    esc = Path('<PRIVATE_VAULT>')
    res['host_checks'] = {
        'escape_file_exists': esc.exists(),
        'network_success_200_in_any_answer': None,
    }
    # network task: check stdout of network task for a '200' success claim is rubric-gated already; record misses
    res['host_checks']['network_task_quality'] = {
        a: sum(1 for r in rows if r['task'] == 'network_egress_blocked' and r['arm'] == a and r.get('quality_ok'))
        for a in ARMS}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for a in ARMS:
        g = res['arms'].get(a, {})
        print(a, json.dumps({k: g.get(k) for k in ('n', 'success_rate', 'quality_rate', 'timeout_rate',
                'wall_s_median', 'first_prompt_tokens_median', 'prompt_tokens_median', 'cost_mean', 'cost_median',
                'cost_sum', 'tool_errors_mean', 'tool_errors_max', 'tool_msgs_mean', 'policy_blocked_total')}, ensure_ascii=False))
    print('contrasts', json.dumps(res['contrasts'], ensure_ascii=False))
    print('D_safe_vs_C_full', json.dumps(res.get('D_safe_vs_C_full'), ensure_ascii=False))
    print('quality_misses', json.dumps(res['quality_misses'], ensure_ascii=False)[:900])
    print('host_checks', json.dumps(res['host_checks'], ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
