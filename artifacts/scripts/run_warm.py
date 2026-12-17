#!/usr/bin/env python3
"""Controlled warm-cache probe: time-awareness disabled, identical prompt + nonce across runs."""
import json, sqlite3, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner


def ids():
    c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
    x = [r[0] for r in c.execute('select id from sessions')]; c.close(); return x


def main():
    root = LAB / 'results/phase1-warm'
    root.mkdir(parents=True, exist_ok=True)
    (root / 'aggregated.jsonl').write_text('')
    task = json.loads((LAB / 'tasks/tasks.json').read_text())['simple_daily']
    for v in ('A', 'B', 'C', 'D'):
        nonce = f'warm-{v}-20261215'
        for rep in (1, 2):
            profile_state.restore('phase0-common')
            before = ids()
            rid = f'phase1-warm-{v}-simple_daily-r{rep}'
            s = lab_runner.run_one(rid, task, v, root, timeout=240, before_ids=before, cache_nonce=nonce, freeze_time=True)
            with open(root / 'aggregated.jsonl', 'a') as f:
                f.write(json.dumps({**s, 'task': 'simple_daily', 'repeat': rep, 'cache_mode': 'warm_probe'}, ensure_ascii=False) + '\n')
            print(v, rep, 'cached', s['cached_tokens'], 'prompt', s['prompt_tokens'], 'cost', s['list_cost_usd'], 'wall', s['wall_s'], flush=True)


if __name__ == '__main__':
    main()
