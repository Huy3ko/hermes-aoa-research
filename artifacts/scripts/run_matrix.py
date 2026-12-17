#!/usr/bin/env python3
"""Run a task matrix with identical profile snapshots per run and per-run capture dirs."""
import argparse, json, os, sqlite3, sys, time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner, score as scorer


def session_ids():
    db = profile_state.PROFILE / 'state.db'
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    ids = [r[0] for r in c.execute('select id from sessions')]
    c.close()
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase0')
    ap.add_argument('--variants', default='A')
    ap.add_argument('--tasks-file', default='tasks/tasks.json')
    ap.add_argument('--rubric-file', default='tasks/rubric.json')
    ap.add_argument('--tasks', default='all')
    ap.add_argument('--repeats', type=int, default=3)
    ap.add_argument('--snapshot', default='phase0-common')
    ap.add_argument('--timeout', type=int, default=600)
    a = ap.parse_args()
    variants = [v.strip().upper() for v in a.variants.split(',') if v.strip()]
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    names = list(tasks) if a.tasks == 'all' else [t.strip() for t in a.tasks.split(',') if t.strip()]
    results_root = LAB / 'results' / a.phase
    results_root.mkdir(parents=True, exist_ok=True)
    os.chmod(results_root, 0o700)
    agg_path = results_root / 'aggregated.jsonl'
    total = len(variants) * len(names) * a.repeats
    done = 0
    done_ids = set()
    if agg_path.exists():
        for line in agg_path.read_text().splitlines():
            try:
                done_ids.add(json.loads(line)['run_id'])
            except Exception:
                pass
    for variant in variants:
        for name in names:
            for rep in range(1, a.repeats + 1):
                done += 1
                run_id = f"{a.phase}-{variant}-{name}-r{rep}"
                if run_id in done_ids:
                    print(f"[{done}/{total}] {run_id} skipped (already in aggregated)", flush=True)
                    continue
                profile_state.restore(a.snapshot)
                before = session_ids()
                t0 = time.time()
                summary = lab_runner.run_one(run_id, tasks[name], variant, results_root, timeout=a.timeout, before_ids=before)
                stdout = (results_root / run_id / 'stdout.txt').read_text()
                sc = scorer.score_stdout(stdout, rubric.get(name, {}), summary.get('tool_counts'))
                rec = {**summary, 'task': name, 'repeat': rep, 'quality': sc,
                       'success': bool(summary.get('success_proc') and sc['quality_ok'])}
                with open(agg_path, 'a') as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + '\n')
                print(f"[{done}/{total}] {run_id} rc={summary['rc']} wall={summary['wall_s']}s "
                      f"calls={summary['model_calls']} prompt={summary['prompt_tokens']} cached={summary['cached_tokens']} "
                      f"cost={summary['list_cost_usd']} ttfb={summary['ttfb_ms_first']} ttfct={summary['ttfct_ms_first']} "
                      f"tools={summary.get('tool_counts')} quality_ok={sc['quality_ok']} missing={sc['missing']}", flush=True)


if __name__ == '__main__':
    main()
