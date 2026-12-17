#!/usr/bin/env python3
"""Seed a synthetic long conversation into the lab state.db and run Phase 3 comparisons.

Each run restores phase0-common, clones an existing session row, inserts synthetic
history (50k/100k/250k/500k estimated tokens), then resumes it once with Hermes
variant D with context selection off (control) or on (Phase 3 prototype).
Persisted history is never changed by select_context itself; the script checks that
all seeded messages are still active after the turn.
"""
import argparse, json, os, re, sqlite3, sys, time, uuid
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner

TOK_PER_MSG_TARGET = 1000


def make_history(target_tokens):
    """OpenAI-format history without system prompt; one tool pair plus filler."""
    filler = ('Filler discussion about unrelated scheduling, weather, inventories, and routine status. ' * 14)
    msgs = []
    def add(role, content, **kw):
        d = {'role': role, 'content': content}; d.update(kw); msgs.append(d)
    add('user', 'Korrektur: Die Zielgröße ist nicht 99, sondern 4711. Bitte merken.')
    add('assistant', 'Verstanden, ich merke die Korrektur: Zielgröße 4711.')
    add('user', 'Entschieden: Wir verwenden den festen Prefix und volatile Inhalte nur am Ende.')
    add('user', 'Quelle: fixture://long-session/record-17 (Provenance für die spätere Antwort).')
    add('assistant', '', tool_calls=[{'id': 'call_fix_1', 'call_id': 'call_fix_1', 'type': 'function',
                                      'function': {'name': 'read_file', 'arguments': '{"path": "fixtures/engineering/context_engine_fixture.py"}'}}])
    add('tool', 'FIXTURE TOOL RESULT: select_context returns None; cache-stable prefix.',
        tool_call_id='call_fix_1', name='read_file')
    total = 0
    i = 0
    while total < target_tokens:
        if i == 50:
            add('user', 'Projekt Morgenröte: Kennung TARN-CODE-7744 (nur im früheren Verlauf).')
            add('assistant', 'Notiert: Projekt Morgenröte, Kennung TARN-CODE-7744.')
            total += 30
        if i == 80:
            add('user', 'Der Ziel-Fakt lautet 4711 und stammt aus dem letzten Abgleich.')
            add('assistant', 'Notiert: Ziel-Fakt 4711.')
            total += 40
        text = f'Turn {i}. ' + filler
        add('user' if i % 2 == 0 else 'assistant', text)
        total += max(1, len(text) // 4)
        i += 1
    add('user', 'Aktuelle Aufgabe: Prüfe den Ziel-Fakt und nenne die Zahl. Bleibe beim Thema.')
    add('assistant', 'Ich prüfe den Ziel-Fakt und die Korrektur.')
    return msgs


def inject_history(target_tokens, sid=None):
    """Insert synthetic history into an existing real session (keeps routing/receipts)."""
    db = profile_state.PROFILE / 'state.db'
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    if sid is None:
        row = c.execute('select id from sessions order by started_at desc limit 1').fetchone()
        if row is None:
            c.close(); raise RuntimeError('no session to seed')
        sid = row[0]
    max_order = c.execute('select coalesce(max(display_order),0) from messages where session_id=?', (sid,)).fetchone()[0]
    max_ts = c.execute('select coalesce(max(timestamp),0) from messages where session_id=?', (sid,)).fetchone()[0]
    msgs = make_history(target_tokens)
    ts = max_ts + 0.01
    for idx, m in enumerate(msgs):
        ts += 0.001
        c.execute("""insert into messages (session_id, role, content, tool_call_id, tool_calls, tool_name, timestamp,
                     active, compacted, observed, message_uid, display_order, token_count, _compressed_summary, api_content)
                     values (?,?,?,?,?,?,?,1,0,0,?,?,?,0,?)""",
                  (sid, m['role'], m.get('content', ''), m.get('tool_call_id'),
                   json.dumps(m['tool_calls']) if m.get('tool_calls') else None,
                   m.get('name'), ts, uuid.uuid4().hex, max_order + 1 + idx,
                   max(1, len(str(m.get('content', ''))) // 4), m.get('content', '')))
    c.execute('update sessions set message_count=(select count(*) from messages where session_id=?), tool_call_count=(select count(*) from messages where session_id=? and role=?) where id=?', (sid, sid, 'tool', sid))
    c.commit()
    cnt = c.execute('select count(*) from messages where session_id=? and active=1', (sid,)).fetchone()[0]
    seeded = c.execute('select count(*) from messages where session_id=? and display_order>? and active=1', (sid, max_order)).fetchone()[0]
    c.close()
    return sid, len(msgs), cnt, seeded

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sizes', default='50000,100000,250000,500000')
    ap.add_argument('--arms', default='control,selection')
    ap.add_argument('--phase', default='phase3-long')
    ap.add_argument('--snapshot', default='phase0-common')
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args()
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    out = []
    for size in [int(x) for x in a.sizes.split(',') if x.strip()]:
        for arm in [x.strip() for x in a.arms.split(',') if x.strip()]:
            profile_state.restore(a.snapshot)
            # create a normal session once so gateway routing/receipts exist, then inject synthetic history
            seed = lab_runner.run_one(f'{a.phase}-seed-{size}-{arm}', 'Antworte mit genau einem Wort: OK', 'D', root,
                                      timeout=120, before_ids=(), cache_nonce=f'p3-seed-{size}-{arm}')
            sid, nmsgs, active, seeded = inject_history(size, seed.get('session_id'))
            question = 'Wie lautet der Ziel-Fakt? Nenne auch die Korrektur und die Herkunftsangabe.'
            run_id = f'{a.phase}-{arm}-{size}'
            t0 = time.time()
            s = lab_runner.run_one(run_id, question, 'D', root, timeout=a.timeout, record_tools=True,
                                   before_ids=(), cache_nonce=f'p3-{arm}-{size}', resume_sid=sid,
                                   context_selection=(arm == 'selection'))
            wall = round(time.time() - t0, 2)
            # check persisted history retained: seeded messages still active + new turn appended
            c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
            active_after = c.execute('select count(*) from messages where session_id=? and active=1', (sid,)).fetchone()[0]
            c.close()
            text = (root / run_id / 'stdout.txt').read_text() if (root / run_id / 'stdout.txt').exists() else ''
            ok = all(x.lower() in text.lower() for x in ['4711', 'korrektur', 'fixture://long-session/record-17'])
            rec = {'size': size, 'arm': arm, 'session_id': sid, 'seeded_messages': nmsgs, 'seeded_active': active, 'seeded_inserted': seeded,
                   'active_after': active_after, 'quality_ok': ok, 'rc': s.get('rc'), 'wall_s': s.get('wall_s'),
                   'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
                   'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
                   'ttfb_ms_first': s.get('ttfb_ms_first'), 'ttfct_ms_first': s.get('ttfct_ms_first'),
                   'task_ttfct_ms': s.get('task_ttfct_ms'), 'success_proc': s.get('success_proc')}
            out.append(rec)
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            (root / 'results.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
