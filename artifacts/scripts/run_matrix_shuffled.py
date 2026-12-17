#!/usr/bin/env python3
"""Shuffled A/B/C matrix with controlled cold/warm cache per (variant, task) cell."""
import argparse, hashlib, json, os, random, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer


def session_ids():
    c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
    ids = [r[0] for r in c.execute('select id from sessions')]
    c.close()
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase1-r3')
    ap.add_argument('--variants', default='A,B,C')
    ap.add_argument('--tasks-file', default='tasks/tasks.json')
    ap.add_argument('--rubric-file', default='tasks/rubric.json')
    ap.add_argument('--repeats', type=int, default=3)
    ap.add_argument('--snapshot', default='phase0-common')
    ap.add_argument('--timeout', type=int, default=360)
    ap.add_argument('--seed', default='20261215-phase1')
    a = ap.parse_args()
    variants = [v.strip().upper() for v in a.variants.split(',') if v.strip()]
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    agg = root / 'aggregated.jsonl'
    done_ids = set()
    if agg.exists():
        for line in agg.read_text().splitlines():
            try: done_ids.add(json.loads(line)['run_id'])
            except Exception: pass
    cells = [(v, t) for v in variants for t in tasks]
    rng = random.Random(a.seed)
    rng.shuffle(cells)
    total = len(cells) * a.repeats
    done = 0
    for variant, task in cells:
        nonce = hashlib.sha256(f"{a.seed}:{variant}:{task}".encode()).hexdigest()[:12]
        for rep in range(1, a.repeats + 1):
            done += 1
            run_id = f"{a.phase}-{variant}-{task}-r{rep}"
            if run_id in done_ids:
                print(f"[{done}/{total}] {run_id} skipped", flush=True)
                continue
            profile_state.restore(a.snapshot)
            before = session_ids()
            summary = lab_runner.run_one(run_id, tasks[task], variant, root, timeout=a.timeout,
                                         before_ids=before, cache_nonce=nonce)
            out = (root / run_id / 'stdout.txt').read_text()
            sc = scorer.score_stdout(out, rubric.get(task, {}), summary.get('tool_counts'))
            rec = {**summary, 'task': task, 'repeat': rep, 'cache_nonce': nonce,
                   'cache_mode': 'cold_attempt' if rep == 1 else 'warm_attempt', 'quality': sc,
                   'success': bool(summary.get('success_proc') and sc['quality_ok'])}
            with open(agg, 'a') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            print(f"[{done}/{total}] {run_id} rc={summary['rc']} wall={summary['wall_s']} calls={summary['model_calls']} "
                  f"prompt={summary['prompt_tokens']} cached={summary['cached_tokens']} cost={summary['list_cost_usd']} "
                  f"ttfb={summary['ttfb_ms_first']} ttfct={summary['ttfct_ms_first']} "
                  f"tools={summary.get('tool_counts')} q={sc['quality_ok']} {sc['missing']}", flush=True)


if __name__ == '__main__':
    main()
