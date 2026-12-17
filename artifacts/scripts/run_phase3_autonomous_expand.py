#!/usr/bin/env python3
"""Autonomous expand demo: no user 'expand' instruction; model must decide to retrieve omitted history."""
import glob, json, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, run_phase3_long as rp, run_phase3_matrix as pm


def main():
    root = LAB / 'results/phase3-autonomous-expand'; root.mkdir(parents=True, exist_ok=True)
    profile_state.restore('phase0-common')
    seed = lab_runner.run_one('phase3-auto-seed', 'Antworte mit genau einem Wort: OK', 'D', root,
                              timeout=120, before_ids=(), cache_nonce='p3-auto-seed')
    sid, nmsgs, active, inserted = rp.inject_history(50000, seed.get('session_id'))
    h0, n0, maxid = pm.history_hash(sid, profile_state.PROFILE / 'state.db')
    q = ('Welche vierstellige Zahl gehört zu dem Vorhaben, dessen Name mit Morgen beginnt? '
         'Sie wurde als vertrauliche Notiz notiert. Rate nicht; sieh zuerst in der Chronik nach und nenne sie wörtlich.')
    s = lab_runner.run_one('phase3-auto-turn', q, 'D', root, timeout=300, before_ids=(), cache_nonce='p3-auto-1',
                           resume_sid=sid, context_selection=True)
    text = (root / 'phase3-auto-turn' / 'stdout.txt').read_text() if (root / 'phase3-auto-turn' / 'stdout.txt').exists() else ''
    # per-model-call prompt tokens
    calls = []
    for f in sorted(glob.glob(str(root / 'phase3-auto-turn' / 'meta-*.json'))):
        m = json.load(open(f)); u = m.get('usage') or {}
        if u.get('prompt_tokens'):
            calls.append({'meta': Path(f).name, 'prompt_tokens': u.get('prompt_tokens'),
                          'ttfct_ms': m.get('ttfct_ms'), 'total_ms': m.get('total_ms')})
    h1, n1, _ = pm.history_hash(sid, profile_state.PROFILE / 'state.db', max_id=maxid)
    rec = {'session_id': sid, 'quality_ok': ('TARN-CODE-7744' in text), 'integrity_ok': h1 == h0,
           'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
           'list_cost_usd': s.get('list_cost_usd'), 'task_ttfct_ms': s.get('task_ttfct_ms'),
           'wall_s': s.get('wall_s'), 'tool_counts': s.get('tool_counts'), 'calls': calls,
           'answer': text[:500]}
    (root / 'result.json').write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    print(json.dumps(rec, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
