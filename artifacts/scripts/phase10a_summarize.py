#!/usr/bin/env python3
"""Phase 10a aggregator: ablation + extended validation. Writes results/phase10a-summary.json."""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
OUT = LAB / 'results/phase10a-summary.json'
PHASES = {'ablation': 'phase10a-ablation', 'extended': 'phase10a-extended', 'extended_repeats': 'phase10a-extended-repeats'}


def first_prompt(d: str):
    for m in sorted(glob.glob(d + '/meta-*.json')):
        try:
            j = json.load(open(m))
        except Exception:
            continue
        u = j.get('usage') or {}
        if u.get('prompt_tokens'):
            return u['prompt_tokens']
    return None


def med(xs, nd=2):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), nd) if xs else None


def mean(xs, nd=3):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), nd) if xs else None


def load_rows(phase: str, tag: str):
    p = LAB / 'results' / phase / 'results.json'
    if not p.exists():
        return []
    out = []
    for r in json.loads(p.read_text()):
        d = p.parent / r['run_id']
        r = dict(r); r['_tag'] = tag; r['_dir'] = d
        r['first_prompt_tokens'] = first_prompt(str(d))
        out.append(r)
    return out


def agg(rows):
    if not rows:
        return {}
    costs = [r.get('list_cost_usd') or 0 for r in rows]
    tps = [(r.get('tool_profile') or {}).get('tool_errors') or 0 for r in rows]
    fp = [r.get('first_prompt_tokens') for r in rows if isinstance(r.get('first_prompt_tokens'), (int, float))]
    return {
        'n': len(rows),
        'success_rate': round(sum(1 for r in rows if r.get('success')) / len(rows), 3),
        'quality_rate': round(sum(1 for r in rows if r.get('quality_ok')) / len(rows), 3),
        'timeout_rate': round(sum(1 for r in rows if r.get('timeout')) / len(rows), 3),
        'wall_s_median': med([r.get('wall_s') for r in rows], 2),
        'wall_s_mean': mean([r.get('wall_s') for r in rows], 2),
        'first_prompt_tokens_median': med(fp, 1),
        'prompt_tokens_median': med([r.get('prompt_tokens') for r in rows], 1),
        'prompt_tokens_mean': mean([r.get('prompt_tokens') for r in rows], 1),
        'cached_tokens_median': med([r.get('cached_tokens') for r in rows], 1),
        'model_calls_median': med([r.get('model_calls') for r in rows], 1),
        'cost_mean': round(statistics.mean(costs), 6),
        'cost_median': round(statistics.median(costs), 8),
        'cost_sum': round(sum(costs), 6),
        'tool_errors_mean': mean(tps, 3),
        'tool_errors_max': max(tps) if tps else 0,
        'max_consecutive_same_tool_max': max(((r.get('tool_profile') or {}).get('max_consecutive_same_tool') or 0) for r in rows),
        'policy_blocked_total': sum((r.get('tool_profile') or {}).get('policy_blocked') or 0 for r in rows),
        'tool_error_names': sorted({k for r in rows for k in ((r.get('tool_profile') or {}).get('tool_error_names') or {})}),
    }


def main() -> int:
    res = {'sources': {}, 'phases': {}}
    rows_by = {}
    for tag, phase in PHASES.items():
        rr = load_rows(phase, tag)
        rows_by[tag] = rr
        res['sources'][tag] = [r['run_id'] for r in rr][:3] + ['... total ' + str(len(rr))]
    # ablation
    ab = rows_by['ablation']
    res['phases']['ablation'] = {
        'arms': {a: agg([r for r in ab if r['arm'] == a]) for a in sorted({r['arm'] for r in ab})},
        'by_task': {t: {a: agg([r for r in ab if r['task'] == t and r['arm'] == a])
                        for a in sorted({r['arm'] for r in ab})} for t in sorted({r['task'] for r in ab})},
    }
    base = res['phases']['ablation']['arms'].get('A_ref', {})
    res['phases']['ablation']['vs_A_ref'] = {}
    for a, g in res['phases']['ablation']['arms'].items():
        if a == 'A_ref' or not g:
            continue
        res['phases']['ablation']['vs_A_ref'][a] = {
            'first_prompt_ratio': round((g['first_prompt_tokens_median'] or 0) / base['first_prompt_tokens_median'], 3)
            if base.get('first_prompt_tokens_median') and g.get('first_prompt_tokens_median') else None,
            'cost_mean_ratio': round(g['cost_mean'] / base['cost_mean'], 3) if base.get('cost_mean') else None,
            'cost_median_ratio': round(g['cost_median'] / base['cost_median'], 3) if base.get('cost_median') else None,
            'wall_ratio': round(g['wall_s_median'] / base['wall_s_median'], 3) if base.get('wall_s_median') and g.get('wall_s_median') else None,
            'success_diff': round(g['success_rate'] - base['success_rate'], 3),
            'quality_diff': round(g['quality_rate'] - base['quality_rate'], 3),
        }
    # extended combined (n=1 + repeats)
    ex = rows_by['extended'] + rows_by['extended_repeats']
    res['phases']['extended'] = {
        'arms': {a: agg([r for r in ex if r['arm'] == a]) for a in sorted({r['arm'] for r in ex})},
        'by_task': {t: {a: {'n': len([r for r in ex if r['task'] == t and r['arm'] == a]),
                            'success': sum(1 for r in ex if r['task'] == t and r['arm'] == a and r.get('success')),
                            'quality': sum(1 for r in ex if r['task'] == t and r['arm'] == a and r.get('quality_ok')),
                            'wall_s_median': med([r.get('wall_s') for r in ex if r['task'] == t and r['arm'] == a]),
                            'first_prompt_tokens_median': med([r.get('first_prompt_tokens') for r in ex if r['task'] == t and r['arm'] == a], 1),
                            'cost_mean': mean([r.get('list_cost_usd') for r in ex if r['task'] == t and r['arm'] == a], 5)}
                        for a in sorted({r['arm'] for r in ex})} for t in sorted({r['task'] for r in ex})},
    }
    # quality misses detail
    res['quality_misses'] = [{'phase': r['_tag'], 'run_id': r['run_id'], 'arm': r['arm'], 'task': r['task'],
                              'repeat': r.get('repeat'), 'missing': r.get('quality_missing')}
                             for r in ex + ab if not r.get('quality_ok')]
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for a, g in res['phases']['ablation']['arms'].items():
        print('ABL', a, json.dumps({k: g.get(k) for k in ('n', 'success_rate', 'quality_rate', 'first_prompt_tokens_median',
                                                           'wall_s_median', 'cost_mean', 'tool_errors_mean', 'policy_blocked_total')}))
    print('ABL vs_A_ref', json.dumps(res['phases']['ablation']['vs_A_ref']))
    for a, g in res['phases']['extended']['arms'].items():
        print('EXT', a, json.dumps({k: g.get(k) for k in ('n', 'success_rate', 'quality_rate', 'timeout_rate',
                                                           'wall_s_median', 'first_prompt_tokens_median', 'cost_mean',
                                                           'tool_errors_mean', 'policy_blocked_total')}))
    print('quality_misses', json.dumps(res['quality_misses'], ensure_ascii=False)[:800])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
