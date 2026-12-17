#!/usr/bin/env python3
"""Aggregate detailed token/cost breakdown from capture metas for Phase 4 runs."""
import glob, json, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')

def one(rdir):
    prompt = cached = reasoning = output = 0; cost = 0.0; calls = 0; meta = []
    for f in sorted(Path(rdir).glob('meta-*.json')):
        try: m = json.load(open(f))
        except Exception: continue
        u = m.get('usage') or {}
        if not u.get('prompt_tokens'): continue
        calls += 1
        p = int(u.get('prompt_tokens') or 0); prompt += p
        cached += int(((u.get('prompt_tokens_details') or {}).get('cached_tokens')) or 0)
        reasoning += int(((u.get('completion_tokens_details') or {}).get('reasoning_tokens')) or 0)
        output += int(u.get('completion_tokens') or 0)
        cost += float(((u.get('opencode') or {}).get('list_cost')) or 0.0)
        meta.append(m)
    return {'calls': calls, 'prompt': prompt, 'cached': cached, 'uncached_input': prompt - cached,
            'reasoning': reasoning, 'output': output, 'cost': round(cost, 8),
            'metas': len(meta)}

def main():
    phases = ['phase4-e4-lean2', 'phase4-e4-probe2', 'phase4-e4-probe3', 'phase4-e4-adaptive', 'phase4-fn2']
    out = {}
    for ph in phases:
        p = LAB / 'results' / ph / 'results.json'
        if not p.exists(): continue
        data = json.loads(p.read_text())
        rows = data.get('results', data) if isinstance(data, dict) else data
        agg = []
        for r in rows:
            if 'task' not in r: continue
            rid = r.get('run_id') or f"phase4-adaptive-{r['task']}"
            b = one(LAB / 'results' / ph / rid)
            b.update({'task': r['task'], 'arm': r.get('arm', 'adaptive'), 'quality': r.get('quality_ok') or (r.get('quality') or {}).get('quality_ok')})
            agg.append(b)
        out[ph] = agg
    # policies single-run dirs
    for name, rid in [('probe2', 'phase4-probe2-personal'), ('probe3', 'phase4-probe3-personal2'), ('fn_on_old', None)]:
        pass
    # probe2/probe3 result.json has no task; add manually
    for name, ph, rid in [('C_probe2', 'phase4-e4-probe2', 'phase4-probe2-personal'), ('C_probe3_preview', 'phase4-e4-probe3', 'phase4-probe3-personal2')]:
        b = one(LAB / 'results' / ph / rid); b.update({'task': 'personal_memory_cross_session', 'arm': name}); out.setdefault('single', []).append(b)
    (LAB / 'results/phase4-token-breakdown.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    for ph, rows in out.items():
        print('\n==', ph)
        for b in rows:
            print(b.get('arm'), b.get('task'), 'q', b.get('quality'), 'calls', b['calls'], 'prompt', b['prompt'], 'cached', b['cached'], 'uncached', b['uncached_input'], 'reason', b['reasoning'], 'out', b['output'], 'cost', b['cost'])

if __name__ == '__main__': main()
