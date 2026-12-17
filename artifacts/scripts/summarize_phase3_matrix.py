#!/usr/bin/env python3
"""Aggregate Phase 3 long-session matrix results."""
import json, statistics, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
phase = sys.argv[1] if len(sys.argv) > 1 else 'phase3-r3'
p = LAB / 'results' / phase / 'results.json'
d = json.loads(p.read_text())
rows = d['results'] if isinstance(d, dict) else d
by = {}
for r in rows:
    by.setdefault((r['size'], r['arm']), []).append(r)
summary = []
for (size, arm), rs in sorted(by.items()):
    succ = [r for r in rs if r['quality_ok']]
    def mean(k, arr=rs):
        vals = [r.get(k) for r in arr if r.get(k) is not None]
        return round(statistics.mean(vals), 4) if vals else None
    def median(k, arr=rs):
        vals = [r.get(k) for r in arr if r.get(k) is not None]
        return round(statistics.median(vals), 4) if vals else None
    summary.append({
        'size': size, 'arm': arm, 'n': len(rs), 'quality_ok_n': len(succ),
        'integrity_ok_n': sum(1 for r in rs if r.get('integrity_ok')),
        'timeouts_n': sum(1 for r in rs if (r.get('model_calls') or 0) == 0),
        'mean_model_calls': mean('model_calls'), 'mean_prompt_tokens': mean('prompt_tokens'),
        'mean_cached_tokens': mean('cached_tokens'), 'mean_cost_usd': round(statistics.mean(r['list_cost_usd'] for r in rs), 8),
        'mean_ttfb_ms': mean('ttfb_ms_first'), 'median_ttfb_ms': median('ttfb_ms_first'),
        'mean_task_ttfct_proxy_ms': mean('task_ttfct_proxy_ms'), 'median_task_ttfct_proxy_ms': median('task_ttfct_proxy_ms'),
        'mean_wall_s': mean('wall_s'), 'median_wall_s': median('wall_s'),
        'mean_tool_overhead_s': mean('tool_overhead_s'),
        'mean_tools_per_turn': mean('tools', []) if False else None,
    })
out = {'phase': phase, 'summary': summary, 'raw_file': str(p.relative_to(LAB))}
(LAB / 'results' / phase / 'summary.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
print(json.dumps(summary, indent=2, ensure_ascii=False))
print('--- comparison control vs selection ---')
for size in sorted({r['size'] for r in rows}):
    c = next((x for x in summary if x['size'] == size and x['arm'] == 'control'), None)
    s = next((x for x in summary if x['size'] == size and x['arm'] == 'selection'), None)
    if c and s and c['mean_cost_usd']:
        print(size, 'cost ratio sel/ctrl', round(s['mean_cost_usd'] / c['mean_cost_usd'], 3),
              'cost saving %', round(100 * (1 - s['mean_cost_usd'] / c['mean_cost_usd']), 1),
              'prompt ratio', round((s['mean_prompt_tokens'] or 0) / max(c['mean_prompt_tokens'] or 1, 1), 3),
              'ttfct c/s', c['mean_task_ttfct_proxy_ms'], s['mean_task_ttfct_proxy_ms'],
              'wall c/s', c['mean_wall_s'], s['mean_wall_s'],
              'quality', c['quality_ok_n'], s['quality_ok_n'], '/', c['n'], s['n'])


if __name__ == '__main__':
    pass
