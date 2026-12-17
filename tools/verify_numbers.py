#!/usr/bin/env python3
"""Verify the headline numbers in this repository from the sanitized result JSON only."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / 'artifacts' / 'results'


def load(name):
    return json.loads((R / name).read_text())


def main() -> int:
    out = {}
    p9s = load('phase9-summary.json')['arms']
    r9 = load('phase9-matrix/results.json') + load('phase9-matrix-repeats/results.json')
    p9 = {}
    for a in sorted({r['arm'] for r in r9}):
        rr = [r for r in r9 if r['arm'] == a]
        p9[a] = {'n': len(rr), 'list_cost_usd_mean': sum(r.get('list_cost_usd') or 0 for r in rr) / len(rr),
                 'prompt_tokens_median': p9s[a].get('prompt_tokens_median'),
                 'quality_rate': p9s[a].get('quality_rate')}
    p10b = load('phase10b-summary.json')['arms']
    p10c = load('phase10c-summary.json')['arms']
    out['phase9_arms'] = {a: {'n': v['n'], 'cost_mean': v['list_cost_usd_mean'],
                              'prompt_median': v['prompt_tokens_median'],
                              'quality_rate': v['quality_rate']} for a, v in p9.items()}
    out['phase10b_arms'] = {a: {'n': v['n'], 'cost_mean': v['cost_mean'],
                                'first_prompt_median': v['first_prompt_tokens_median'],
                                'quality_rate': v['quality_rate']} for a, v in p10b.items()}
    out['phase10c_arms'] = {a: {'cost_sum': v['cost_sum'], 'prompt_sum': v['prompt_tokens_sum'],
                                'scored_turns': v['scored_turns']} for a, v in p10c.items()}
    b10 = load('phase10b-blind-summary.json')['arms']
    b10c = load('phase10c-blind-summary.json')['arms']
    out['blind_10b_raw_totals'] = {a: [i['total'] for i in v['items']] for a, v in b10.items()}
    out['blind_10c_raw_totals'] = {a: [i['total'] for i in v['items']] for a, v in b10c.items()}
    runs10b = load('phase10b-matrix/results.json') + load('phase10b-matrix-repeats/results.json')
    runs10c = load('phase10c-multiturn/results.json')
    scored_turns_10c = sum(len(r['steps']) for r in runs10c)
    gaps_10c = sum(1 for r in runs10c if r.get('gap'))
    out['samples'] = {'phase10b_runs': len(runs10b), 'phase10c_scored_turns': scored_turns_10c,
                      'phase10c_gap_turns': gaps_10c, 'phase10c_total_turns': scored_turns_10c + gaps_10c,
                      'total_scored_runs_turns': len(runs10b) + scored_turns_10c}
    ev = load('CACHE-ECONOMICS-EVIDENCE.json')
    out['cache_medians'] = ev.get('phase_cache_medians')
    # sanity assertions matching the study headline claims
    assert out['samples']['phase10b_runs'] == 69
    assert scored_turns_10c == 48 and gaps_10c == 3
    assert out['samples']['total_scored_runs_turns'] == 117
    assert round((1 - p9['C']['list_cost_usd_mean'] / p9['A']['list_cost_usd_mean']) * 100, 1) == 58.9
    assert round((1 - p9['D']['list_cost_usd_mean'] / p9['A']['list_cost_usd_mean']) * 100, 1) == 60.8
    assert round((1 - p10c['C_full']['cost_sum'] / p10c['A_ref']['cost_sum']) * 100, 1) == 60.7
    assert round((1 - p10c['D_safe']['cost_sum'] / p10c['A_ref']['cost_sum']) * 100, 1) == 64.0
    assert out['blind_10b_raw_totals']['A_ref'] == [8, 8, 8, 7]
    assert out['blind_10c_raw_totals']['C_full'] == [8, 8, 8, 8]
    print(json.dumps(out, indent=1))
    print('VERIFY_NUMBERS_OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
