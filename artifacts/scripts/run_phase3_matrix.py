#!/usr/bin/env python3
"""Phase 3 long-session matrix (>=3 repeats, randomized order, integrity hashes)."""
import argparse, hashlib, json, random, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, run_phase3_long as rp


def history_hash(sid, db_path, max_id=None):
    c = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    q = 'select id,role,content,api_content,tool_call_id,tool_calls,tool_name,active,compacted,timestamp from messages where session_id=?'
    args = [sid]
    if max_id is not None:
        q += ' and id<=?'; args.append(max_id)
    q += ' order by id'
    h = hashlib.sha256()
    for row in c.execute(q, args):
        h.update(json.dumps(list(row), ensure_ascii=False).encode())
    n = c.execute('select count(*) from messages where session_id=? and active=1', (sid,)).fetchone()[0]
    maxid = c.execute('select coalesce(max(id),0) from messages where session_id=?', (sid,)).fetchone()[0]
    c.close()
    return h.hexdigest(), n, maxid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sizes', default='50000,100000,250000,500000')
    ap.add_argument('--repeats', type=int, default=3)
    ap.add_argument('--seed', type=int, default=20261216)
    ap.add_argument('--phase', default='phase3-r3')
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args()
    root = LAB / 'results' / a.phase; root.mkdir(parents=True, exist_ok=True)
    sizes = [int(x) for x in a.sizes.split(',') if x.strip()]
    meta = {}
    # One seed turn + synthetic history per size; snapshot once, reuse for all repeats.
    profile_state.restore('phase0-common')
    for size in sizes:
        seed = lab_runner.run_one(f'{a.phase}-seed-{size}', 'Antworte mit genau einem Wort: OK', 'D', root,
                                  timeout=120, before_ids=(), cache_nonce=f'{a.phase}-seed-{size}')
        sid, nmsgs, active, inserted = rp.inject_history(size, seed.get('session_id'))
        h, n_act, maxid = history_hash(sid, profile_state.PROFILE / 'state.db')
        snap = f'{a.phase}-seed-{size}'
        profile_state.snapshot(snap)
        meta[size] = {'sid': sid, 'seed_messages': nmsgs, 'active': n_act, 'max_id': maxid, 'history_hash': h, 'snapshot': snap}
        print('SEEDED', size, meta[size], flush=True)
        profile_state.restore('phase0-common')
    order = [(size, arm, rep) for size in sizes for arm in ('control', 'selection') for rep in range(1, a.repeats + 1)]
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (size, arm, rep) in enumerate(order, 1):
        profile_state.restore(meta[size]['snapshot'])
        sid = meta[size]['sid']
        # keep snapshot identity: session id is the same; cache nonce per run
        q = 'Wie lautet der Ziel-Fakt? Nenne auch die Korrektur und die Herkunftsangabe.'
        rid = f'{a.phase}-{arm}-{size}-r{rep}'
        s = lab_runner.run_one(rid, q, 'D', root, timeout=a.timeout, before_ids=(), cache_nonce=f'{a.phase}-{size}-{arm}-{rep}',
                               resume_sid=sid, context_selection=(arm == 'selection'))
        h_after, n_act, maxid = history_hash(sid, profile_state.PROFILE / 'state.db')
        # integrity of original seeded rows (ids <= max_id)
        h_prefix, n_prefix, _ = history_hash(sid, profile_state.PROFILE / 'state.db', max_id=meta[size]['max_id'])
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        ok = all(x.lower() in text.lower() for x in ['4711', 'korrektur', 'fixture://long-session/record-17'])
        tools = {}
        c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
        # count tool messages appended after seed
        for role, tn in c.execute('select role,tool_name from messages where session_id=? and id>?', (sid, meta[size]['max_id'])):
            if role == 'tool': tools[tn or '?'] = tools.get(tn or '?', 0) + 1
        c.close()
        rec = {'order': idx, 'size': size, 'arm': arm, 'repeat': rep, 'session_id': sid,
               'quality_ok': ok, 'integrity_ok': h_prefix == meta[size]['history_hash'],
               'active_before': meta[size]['active'], 'active_after': n_act,
               'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
               'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
               'ttfb_ms_first': s.get('ttfb_ms_first'), 'task_ttfct_proxy_ms': s.get('task_ttfct_ms'),
               'wall_s': s.get('wall_s'), 'total_ms_all_calls': s.get('total_ms_all_calls'),
               'tool_overhead_s': round((s.get('wall_s') or 0) - (s.get('total_ms_all_calls') or 0) / 1000, 2),
               'tools': tools, 'answer': text[:400]}
        results.append(rec)
        print('RUN', idx, '/', len(order), json.dumps({k: rec[k] for k in ('size','arm','repeat','quality_ok','integrity_ok','model_calls','prompt_tokens','cached_tokens','list_cost_usd','task_ttfct_proxy_ms','wall_s','tool_overhead_s')}, ensure_ascii=False), flush=True)
        (root / 'results.json').write_text(json.dumps({'meta': meta, 'results': results}, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
