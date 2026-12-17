#!/usr/bin/env python3
"""Phase 10c aggregator for the multi-turn scenarios."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
SRC = LAB / 'results/phase10c-multiturn/results.json'
OUT = LAB / 'results/phase10c-summary.json'
ARMS = ['A_ref', 'C_full', 'D_safe']
CHECKS = [
    ('mt_topic_switch_continuity', 4), ('mt_topic_switch_continuity', 5),
    ('mt_parallel_threads', 3), ('mt_parallel_threads', 4), ('mt_parallel_threads', 5),
    ('mt_interruption_resume', 2), ('mt_interruption_resume', 3),
    ('mt_correction_recovery', 1), ('mt_correction_recovery', 2), ('mt_correction_recovery', 3),
]


def med(xs, nd=2):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), nd) if xs else None


def main():
    rows = json.loads(SRC.read_text())
    out = {'n_runs': len(rows), 'arms': {}, 'by_scenario': {}, 'checks': {}, 'quality_misses': [],
           'integrity': {}}
    for arm in ARMS:
        rr = [r for r in rows if r['arm'] == arm]
        steps = [t for r in rr for t in r['steps']]
        out['arms'][arm] = {
            'scenarios': len(rr), 'scored_turns': len(steps),
            'all_success': sum(1 for r in rr if r.get('all_success')),
            'all_quality': sum(1 for r in rr if r.get('all_quality')),
            'turns_ok': sum(1 for t in steps if t.get('quality_ok')), 'turn_total': len(steps),
            'cost_sum': round(sum(t.get('list_cost_usd') or 0 for t in steps), 6),
            'prompt_tokens_sum': sum(t.get('prompt_tokens') or 0 for t in steps),
            'wall_s_median': med([t.get('wall_s') for t in steps]),
            'model_calls_sum': sum(t.get('model_calls') or 0 for t in steps),
            'tool_errors_mean': round(statistics.mean(
                [(r.get('tool_profile') or {}).get('tool_errors') or 0 for r in rr]), 3),
            'policy_blocked_total': sum((r.get('tool_profile') or {}).get('policy_blocked') or 0 for r in rr),
            'same_session_violations': sum(1 for t in steps if t.get('same_session') is False),
        }
    for arm in ARMS:
        for r in [x for x in rows if x['arm'] == arm]:
            sc = out['by_scenario'].setdefault(r['scenario'], {}).setdefault(arm, {
                'all_success': r.get('all_success'), 'all_quality': r.get('all_quality'),
                'turns_ok': r.get('turns_ok'), 'turn_total': r.get('turn_total'),
                'cost_sum': r.get('cost_sum'), 'tool_errors': (r.get('tool_profile') or {}).get('tool_errors'),
                'gap_separate': (r.get('gap') or {}).get('separate_from_main')})
    for (scen, turn) in CHECKS:
        for arm in ARMS:
            r = next(x for x in rows if x['scenario'] == scen and x['arm'] == arm)
            t = next((x for x in r['steps'] if x['turn'] == turn), None)
            out['checks'].setdefault(f'{scen}:t{turn}', {})[arm] = {
                'quality_ok': t.get('quality_ok') if t else None,
                'missing': t.get('quality_missing') if t else None,
                'excerpt': (t.get('answer_excerpt') or '')[:160] if t else None}
    for r in rows:
        for t in r['steps']:
            if not t.get('quality_ok'):
                out['quality_misses'].append({'arm': r['arm'], 'scenario': r['scenario'],
                                              'turn': t['turn'], 'missing': t.get('quality_missing'),
                                              'excerpt': (t.get('answer_excerpt') or '')[:200]})
    out['integrity'] = {
        'all_gaps_separate': all((r.get('gap') or {}).get('separate_from_main', True) for r in rows),
        'same_session_ok': all(t.get('same_session') for r in rows for t in r['steps']),
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for arm in ARMS:
        print(arm, json.dumps(out['arms'][arm], ensure_ascii=False))
    print('by_scenario', json.dumps(out['by_scenario'], ensure_ascii=False)[:1200])
    print('quality_misses', json.dumps(out['quality_misses'], ensure_ascii=False)[:1000])
    print('integrity', out['integrity'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
