#!/usr/bin/env python3
"""Decompose run costs: extra calls, skill loads, reasoning tokens, cache cost."""
import json, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
IN_RATE = 0.15 / 1_000_000
OUT_RATE = 0.60 / 1_000_000
CACHE_RATE = 0.003 / 1_000_000


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else 'phase1'
    root = LAB / 'results' / phase
    rows = [json.loads(l) for l in (root / 'aggregated.jsonl').read_text().splitlines() if l.strip()]
    by = {}
    for r in rows:
        v = r['variant']
        agg = by.setdefault(v, {'runs': 0, 'model_calls': 0, 'prompt_tokens': 0, 'input_uncached': 0, 'cache_read': 0,
                                'output': 0, 'reasoning': 0, 'list_cost': 0.0, 'skill_view': 0, 'skills_list': 0,
                                'tool_search': 0, 'tool_describe': 0, 'tool_call': 0, 'extra_calls': 0})
        agg['runs'] += 1
        agg['model_calls'] += r['model_calls']
        agg['extra_calls'] += max(0, r['model_calls'] - 1)
        agg['prompt_tokens'] += r['prompt_tokens']
        agg['cache_read'] += r['cached_tokens']
        agg['input_uncached'] += r['prompt_tokens'] - r['cached_tokens']
        agg['output'] += r['completion_tokens']
        agg['reasoning'] += r['reasoning_tokens']
        agg['list_cost'] += r['list_cost_usd']
        tc = r.get('tool_counts') or {}
        for k in ('skill_view', 'skills_list', 'tool_search', 'tool_describe', 'tool_call'):
            agg[k] += tc.get(k, 0)
    for v, a in sorted(by.items()):
        cache_saving = a['cache_read'] * (IN_RATE - CACHE_RATE)
        a['cache_saving_usd'] = round(cache_saving, 6)
        a['uncached_equiv_cost_usd'] = round(a['list_cost'] + cache_saving, 6)
        a['list_cost'] = round(a['list_cost'], 6)
        a['mean_calls_per_run'] = round(a['model_calls'] / a['runs'], 2)
        a['reasoning_per_call'] = round(a['reasoning'] / max(1, a['model_calls']), 1)
    (root / 'decomposition.json').write_text(json.dumps(by, indent=2, ensure_ascii=False))
    for v, a in sorted(by.items()):
        print(v, json.dumps(a, ensure_ascii=False))


if __name__ == '__main__':
    main()
