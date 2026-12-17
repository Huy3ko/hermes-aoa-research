#!/usr/bin/env python3
"""Phase 9 extra aggregation: first-call prompt tokens (from meta-*.json), cost sums, tool-error names.

Regenerates results/phase9-summary-extra.json from results/phase9-matrix*/results.json.
Pure stdlib, read-only.
"""
from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
SRC = [LAB / 'results/phase9-matrix/results.json', LAB / 'results/phase9-matrix-repeats/results.json']
OUT = LAB / 'results/phase9-summary-extra.json'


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


def main() -> int:
    rows = []
    for p in SRC:
        if not p.exists():
            continue
        for r in json.loads(p.read_text()):
            d = p.parent / r['run_id']
            r = dict(r); r['_dir'] = str(d)
            rows.append(r)
    for r in rows:
        r['first_prompt_tokens'] = first_prompt(r['_dir']) if Path(r['_dir']).exists() else None
    extra = {}
    for a in 'ABCD':
        rr = [r for r in rows if r['arm'] == a]
        fp = [r['first_prompt_tokens'] for r in rr if isinstance(r.get('first_prompt_tokens'), int)]
        costs = [r.get('list_cost_usd') or 0 for r in rr]
        extra[a] = {
            'first_prompt_median': statistics.median(fp) if fp else None,
            'first_prompt_min': min(fp) if fp else None,
            'first_prompt_max': max(fp) if fp else None,
            'n_fp': len(fp),
            'err_names': sorted({k for r in rr for k in ((r.get('tool_profile') or {}).get('tool_error_names') or {})}),
            'cost_sum': round(sum(costs), 6),
            'cost_mean': round(statistics.mean(costs), 5),
        }
    extra['by_arm_task_first_prompt'] = {}
    for t in sorted({r['task'] for r in rows}):
        extra['by_arm_task_first_prompt'][t] = {
            a: (statistics.median([r['first_prompt_tokens'] for r in rows
                                   if r['task'] == t and r['arm'] == a
                                   and isinstance(r.get('first_prompt_tokens'), int)] or [0]) or None)
            for a in 'ABCD'}
    extra['failing_wording_only'] = [
        {'run': r['run_id'], 'arm': r['arm'], 'repeat': r['repeat'], 'missing': r.get('quality_missing')}
        for r in rows if not r.get('quality_ok')]
    OUT.write_text(json.dumps(extra, indent=1, ensure_ascii=False))
    print(json.dumps({a: extra[a] for a in 'ABCD'}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
