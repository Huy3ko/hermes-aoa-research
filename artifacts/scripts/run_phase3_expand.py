#!/usr/bin/env python3
"""Phase 3 real expand lifecycle on one resumed 100k-estimate session."""
import json, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, run_phase3_long as rp, run_phase3_matrix as pm


def main():
    root = LAB / 'results/phase3-expand'; root.mkdir(parents=True, exist_ok=True)
    profile_state.restore('phase0-common')
    seed = lab_runner.run_one('phase3-expand-seed', 'Antworte mit genau einem Wort: OK', 'D', root,
                              timeout=120, before_ids=(), cache_nonce='p3-expand-seed')
    sid, nmsgs, active, inserted = rp.inject_history(100000, seed.get('session_id'))
    h0, n0, maxid = pm.history_hash(sid, profile_state.PROFILE / 'state.db')
    turns = [
        ('t1_default', 'Wie lautet der Ziel-Fakt? Nenne auch die Korrektur und die Herkunftsangabe.', ['4711', 'korrektur', 'fixture://long-session/record-17']),
        ('t2_expand', 'Unerwarteter Informationsbedarf: Erweitere den Kontext und nenne die Kennung des Projekts Morgenröte aus dem früheren Verlauf wörtlich.', ['tarn-code-7744']),
        ('t3_complete', 'Danke, die Aufgabe ist abgeschlossen. Antworte nur mit dem Wort FERTIG.', ['fertig']),
    ]
    out = {'session_id': sid, 'seed_messages': nmsgs, 'active_before': n0, 'history_hash_before': h0, 'turns': []}
    for rid, prompt, must in turns:
        s = lab_runner.run_one(f'phase3-expand-{rid}', prompt, 'D', root, timeout=300, before_ids=(), cache_nonce=f'p3-expand-{rid}',
                               resume_sid=sid, context_selection=True)
        text = (root / f'phase3-expand-{rid}' / 'stdout.txt').read_text() if (root / f'phase3-expand-{rid}' / 'stdout.txt').exists() else ''
        ok = all(x in text.lower() for x in must)
        rec = {'turn': rid, 'quality_ok': ok, 'rc': s.get('rc'), 'model_calls': s.get('model_calls'),
               'prompt_tokens': s.get('prompt_tokens'), 'cached_tokens': s.get('cached_tokens'),
               'list_cost_usd': s.get('list_cost_usd'), 'ttfb_ms_first': s.get('ttfb_ms_first'),
               'task_ttfct_proxy_ms': s.get('task_ttfct_ms'), 'wall_s': s.get('wall_s'),
               'tool_counts': s.get('tool_counts'), 'answer': text[:500]}
        out['turns'].append(rec)
        print(rid, json.dumps({k: rec[k] for k in ('quality_ok','model_calls','prompt_tokens','cached_tokens','list_cost_usd','task_ttfct_proxy_ms','wall_s','tool_counts')}, ensure_ascii=False), flush=True)
    h1, n1, _ = pm.history_hash(sid, profile_state.PROFILE / 'state.db', max_id=maxid)
    out['history_integrity'] = (h1 == h0)
    out['active_after'] = n1
    out['total_cost_usd'] = round(sum(t['list_cost_usd'] or 0 for t in out['turns']), 8)
    out['total_wall_s'] = round(sum(t['wall_s'] or 0 for t in out['turns']), 2)
    (root / 'results.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print('INTEGRITY', out['history_integrity'], 'COST', out['total_cost_usd'], 'WALL', out['total_wall_s'])


if __name__ == '__main__':
    main()
