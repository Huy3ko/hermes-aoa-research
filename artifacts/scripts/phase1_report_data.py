#!/usr/bin/env python3
"""Collect Phase 1 comparison data: static prompt breakdown + per-task run aggregates."""
import json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from extract_request_breakdown import analyze
LAB = Path('<AOA_LAB_ROOT>')


def static_for(variant):
    rows = sorted((LAB / 'results/phase1').glob(f'phase1-{variant}-*/request-*.json'))
    if not rows:
        return None
    # first chat-completion capture in the first run of this variant
    for d in sorted((LAB / 'results/phase1').glob(f'phase1-{variant}-*')):
        for req in sorted(d.glob('request-*.json')):
            try:
                j = json.loads(req.read_text())
            except Exception:
                continue
            if j.get('messages') and j.get('stream') is not None:
                return analyze(str(req))
    return None


def main():
    rows = [json.loads(l) for l in (LAB / 'results/phase1/aggregated.jsonl').read_text().splitlines() if l.strip()]
    by = {}
    for r in rows:
        by.setdefault(r['variant'], []).append(r)
    out = {'static': {}, 'variants': {}, 'tasks': []}
    for v in sorted(by):
        rs = by[v]
        succ = [r for r in rs if r.get('success')]
        def mean(key, src=rs):
            xs = [x.get(key) for x in src if x.get(key) is not None]
            return round(statistics.mean(xs), 2) if xs else None
        out['variants'][v] = {
            'runs': len(rs), 'success_n': len(succ),
            'success_rate': round(len(succ) / len(rs), 3),
            'total_cost_usd': round(sum(r['list_cost_usd'] for r in rs), 6),
            'cost_per_success_usd': round(sum(r['list_cost_usd'] for r in rs) / max(1, len(succ)), 6),
            'mean_wall_s': mean('wall_s'),
            'mean_ttfb_ms': mean('ttfb_ms_first'),
            'mean_ttfct_ms_est': None,
            'cache_hit_rate': round(sum(r['cached_tokens'] for r in rs) / max(1, sum(r['prompt_tokens'] for r in rs)), 4),
            'mean_prompt_tokens_per_call': round(statistics.mean(r['prompt_tokens'] / max(1, r['model_calls']) for r in rs), 0),
            'mean_model_calls': mean('model_calls'),
        }
    out['static'] = {v: static_for(v) for v in sorted(by)}
    (LAB / 'results/phase1/report-data.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False)[:3000])


if __name__ == '__main__':
    main()
