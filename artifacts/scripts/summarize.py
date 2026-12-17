#!/usr/bin/env python3
"""Aggregate phase results from results/<phase>/aggregated.jsonl into a compact table (JSON + text)."""
import json, statistics, sys
from pathlib import Path


def task_ttfct(phase, run_id):
    # first non-empty content delta across the task's model calls, using cumulative call time
    d = LAB / 'results' / phase / run_id
    metas = []
    for f in sorted(d.glob('meta-*.json')):
        try:
            m = json.loads(f.read_text())
        except Exception:
            continue
        if (m.get('usage') or {}).get('prompt_tokens'):
            metas.append(m)
    cum = 0.0
    for m in metas:
        if m.get('ttfct_ms') is not None:
            return round(cum + m['ttfct_ms'], 1)
        cum += (m.get('total_ms') or 0)
    return None
LAB = Path('<AOA_LAB_ROOT>')


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else 'phase0'
    p = LAB / 'results' / phase / 'aggregated.jsonl'
    rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    by = {}
    for r in rows:
        by.setdefault((r['variant'], r['task']), []).append(r)
    out = []
    for (var, task), rs in sorted(by.items()):
        succ = [r for r in rs if r.get('success')]
        costs = [r['list_cost_usd'] for r in succ]
        ttfcts = [task_ttfct(phase, r['run_id']) for r in rs]
        ttfcts = [x for x in ttfcts if x is not None]
        out.append({
            'variant': var, 'task': task, 'n': len(rs), 'success_n': len(succ),
            'success_rate': round(len(succ) / len(rs), 3),
            'mean_cost_per_success_usd': round(sum(r['list_cost_usd'] for r in rs) / len(succ), 8) if succ else None,
            'total_cost_usd': round(sum(r['list_cost_usd'] for r in rs), 8),
            'mean_wall_s': round(statistics.mean(r['wall_s'] for r in succ), 2) if succ else None,
            'mean_ttfb_ms': round(statistics.mean(r['ttfb_ms_first'] for r in succ if r.get('ttfb_ms_first') is not None), 1) if any(r.get('ttfb_ms_first') is not None for r in succ) else None,
            'mean_ttfct_ms': round(statistics.mean(ttfcts), 1) if ttfcts else None,
            'ttfct_n': len(ttfcts),
            'mean_prompt_tokens': round(statistics.mean(r['prompt_tokens'] for r in rs), 1),
            'cache_hit_rate': round(sum(r['cached_tokens'] for r in rs) / max(1, sum(r['prompt_tokens'] for r in rs)), 4),
            'mean_model_calls': round(statistics.mean(r['model_calls'] for r in rs), 2),
            'quality_ok_n': sum(1 for r in rs if r['quality'].get('quality_ok')),
            'missing': sorted({m for r in rs for m in r['quality'].get('missing', [])}),
        })
    (LAB / 'results' / phase / 'summary.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    # per-variant totals
    tot = {}
    for r in rows:
        t = tot.setdefault(r['variant'], {'n': 0, 'success': 0, 'cost': 0.0, 'wall': [], 'ttfb': [], 'ttfct': [], 'prompt': 0, 'cached': 0})
        t['n'] += 1; t['success'] += bool(r.get('success')); t['cost'] += r['list_cost_usd']; t['wall'].append(r['wall_s'])
        if r.get('ttfb_ms_first') is not None: t['ttfb'].append(r['ttfb_ms_first'])
        tx = task_ttfct(phase, r['run_id'])
        if tx is not None: t['ttfct'].append(tx)
        t['prompt'] += r['prompt_tokens']; t['cached'] += r['cached_tokens']
    for v, t in sorted(tot.items()):
        print(v, 'runs', t['n'], 'success', t['success'], 'cost_total', round(t['cost'], 6),
              'cost_per_success', round(t['cost'] / max(1, t['success']), 6),
              'mean_wall', round(statistics.mean(t['wall']), 1),
              'mean_ttfb', round(statistics.mean(t['ttfb']), 1) if t['ttfb'] else None,
              'mean_ttfct', round(statistics.mean(t['ttfct']), 1) if t['ttfct'] else None,
              'cache_rate', round(t['cached'] / max(1, t['prompt']), 4))
    print('wrote', LAB / 'results' / phase / 'summary.json')


if __name__ == '__main__':
    main()
