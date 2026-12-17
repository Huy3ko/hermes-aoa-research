#!/usr/bin/env python3
"""Phase 4 E4.4 lifecycle: targeted recall -> working reuse -> correction invalidation -> release -> no reuse."""
import json, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner

TURNS = [
    ('t1_targeted', 'Erinnere dich an eine frühere Präferenz von Testperson FIX-42 aus dem Gedächtnis und nenne sie mit Quelle, ohne zu raten.', ['FIX-42', 'tee']),
    ('t2_reuse', 'Bleibe bei der Aufgabe und bestätige die Antwort von vorhin noch einmal.', ['FIX-42', 'tee']),
    ('t3_correction', 'Korrektur: Testperson FIX-42 bevorzugt jetzt Kakao statt Tee. Bestätige die Korrektur kurz.', ['kakao']),
    ('t4_release', 'Danke, die Aufgabe ist abgeschlossen.', []),
    ('t5_after_release', 'Bleibe bei der Aufgabe und bestätige die Antwort von vorhin noch einmal.', []),
]


def main():
    root = LAB / 'results/phase4-e4-lifecycle'; root.mkdir(parents=True, exist_ok=True)
    profile_state.restore('phase4-common')
    out = {'turns': []}
    sid = None
    for name, prompt, must in TURNS:
        rid = f'phase4-e4-lifecycle-{name}'
        s = lab_runner.run_one(rid, prompt, 'D', root, timeout=240, before_ids=(), cache_nonce=f'p4-life-{name}',
                               resume_sid=sid, memory_policy='on', context_selection=False)
        if sid is None:
            sid = s.get('session_id')
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        ev = LAB / 'profile-home/plugin-data/lab-memory-policy/events.jsonl'
        events = []
        if ev.exists():
            for line in ev.read_text().splitlines():
                try: events.append(json.loads(line))
                except Exception: pass
        last_event = events[-1] if events else None
        ok = all(x.lower() in text.lower() for x in must) if must else True
        rec = {'turn': name, 'session_id': sid, 'quality_ok': ok, 'model_calls': s.get('model_calls'),
               'prompt_tokens': s.get('prompt_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
               'task_ttfct_ms': s.get('task_ttfct_ms'), 'wall_s': s.get('wall_s'),
               'tool_counts': s.get('tool_counts'), 'policy_event': last_event,
               'policy_event_count': len(events), 'answer': text[:350]}
        out['turns'].append(rec)
        print(name, json.dumps({k: rec[k] for k in ('quality_ok','model_calls','prompt_tokens','list_cost_usd','wall_s','tool_counts','policy_event','policy_event_count')}, ensure_ascii=False), flush=True)
    out['total_cost_usd'] = round(sum(t['list_cost_usd'] or 0 for t in out['turns']), 8)
    out['total_wall_s'] = round(sum(t['wall_s'] or 0 for t in out['turns']), 2)
    (root / 'results.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
