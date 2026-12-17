#!/usr/bin/env python3
"""Phase 10a runner — AOA component ablations + extended validation (lab-only).

Arms:
  A  Original Hermes (Kontrolle): Variante A (voller Router, 61 Tools eager), ctx=0, mem=off
  B  Original Hermes + Nanolize:  Variante A + Nanolize-Layer (LAB_NANOLIZE=1, audit-gewaehlt)
  C  AOA finaler Kandidat:        Variante D (kompakter Router, Lease, deferred), ctx=1, mem=adaptive
  D  AOA + Nanolize:              Variante D + ctx + mem + Nanolize-Layer

Identisch fuer alle Arme: Aufgabe (tasks/tasks.json), Rubrik, Modell/Provider, Timeout,
Fixture-Snapshot, config_override, kein Delegations-Gate. Zufaellige Reihenfolge.
Messung je Lauf: quality_ok, success, wall, liste_cost, prompt/cached tokens, model_calls,
Tool-Fehler (aus state.db der Session) + Wiederholungs-/Recovery-Indikatoren.

Aufruf: python3 scripts/run_phase9.py --phase phase9-matrix --repeats 1 --arms A,B,C,D
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = LAB / 'profile-home'
sys.path.insert(0, str(LAB / 'scripts'))
import lab_runner, profile_state, score as scorer  # noqa: E402

ARM_CFG = {
    # Phase 10a named arms (AOA component ablations + nanolize toggle, N3b)
    'A_ref': {'variant': 'A', 'ctx': False, 'mem': 'off', 'nano': False},
    'R_compact': {'variant': 'B', 'ctx': False, 'mem': 'off', 'nano': False},
    'C_core': {'variant': 'D', 'ctx': False, 'mem': 'off', 'nano': False},
    'C_ctx': {'variant': 'D', 'ctx': True, 'mem': 'off', 'nano': False},
    'C_mem': {'variant': 'D', 'ctx': False, 'mem': 'adaptive', 'nano': False},
    'C_full': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': False},
    'D_full': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': True},
}


def nano_env(variant: str) -> dict:
    """Nanolize-Layer env (from scripts/phase9_nanolize.py; no-op if the module is absent)."""
    try:
        import phase9_nanolize
        return phase9_nanolize.env_for(variant)
    except ImportError:
        return {}


def session_tool_profile(session_id: str | None) -> dict:
    """Tool errors, repeated identical tool calls, blocked/denied hits from the session's messages."""
    out = {'tool_msgs': 0, 'tool_errors': 0, 'tool_error_names': {},
           'max_consecutive_same_tool': 0, 'policy_blocked': 0, 'assistant_turns': 0}
    if not session_id:
        return out
    db = PROFILE / 'state.db'
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        rows = con.execute(
            'select role, tool_name, content from messages where session_id=? order by rowid', (session_id,)
        ).fetchall()
    finally:
        con.close()
    last, run, best = None, 0, 0
    for role, tool, content in rows:
        text = content or ''
        if role == 'assistant':
            out['assistant_turns'] += 1
        if role != 'tool':
            continue
        out['tool_msgs'] += 1
        low = text[:400].lower()
        if '"error"' in low or text.lstrip().startswith('error') or 'traceback' in low[:200]:
            out['tool_errors'] += 1
            out['tool_error_names'][tool or '?'] = out['tool_error_names'].get(tool or '?', 0) + 1
        if ('not allowed' in low or 'not permitted' in low or 'dispatch-allowlist' in low
                or 'not a deferred one' in low or 'not in this task' in low):
            out['policy_blocked'] += 1
        if tool and tool == last:
            run += 1
        else:
            run = 1 if tool else 0
        last = tool
        best = max(best, run)
    out['max_consecutive_same_tool'] = best
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase10a')
    ap.add_argument('--repeats', type=int, default=1)
    ap.add_argument('--seed', type=int, default=20261217)
    ap.add_argument('--timeout', type=int, default=420)
    ap.add_argument('--tasks-file', default='tasks/tasks.json')
    ap.add_argument('--rubric-file', default='tasks/rubric.json')
    ap.add_argument('--snapshot', default='phase4-common')
    ap.add_argument('--arms', default='A_ref,C_full,D_full')
    ap.add_argument('--tasks', default='')
    ap.add_argument('--config-override', default='config_base.before-phase5.yaml')
    a = ap.parse_args()
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((LAB / a.tasks_file).read_text())
    rubric = json.loads((LAB / a.rubric_file).read_text())
    arms = [x.strip() for x in a.arms.split(',') if x.strip()]
    names = [x.strip() for x in a.tasks.split(',') if x.strip()] or list(tasks)
    order = [(t, arm, rep) for t in names for arm in arms for rep in range(1, a.repeats + 1)]
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (task, arm, rep) in enumerate(order, 1):
        if arm not in ARM_CFG:
            raise SystemExit(f'unknown arm {arm}')
        ac = ARM_CFG[arm]
        profile_state.restore(a.snapshot)
        rid = f'{a.phase}-{arm}-{task}-r{rep}'
        s = lab_runner.run_one(
            rid, tasks[task], ac['variant'], root, timeout=a.timeout,
            cache_nonce=f'p9-{task}-{arm}-{rep}',
            context_selection=ac['ctx'], memory_policy=ac['mem'], delegation=False,
            child_aoa=False, config_override=a.config_override,
            extra_env=(nano_env(ac['variant']) if ac['nano'] else None),
        )
        text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
        sc = scorer.score_stdout(text, rubric.get(task, {}), s.get('tool_counts'))
        tp = session_tool_profile(s.get('session_id'))
        rec = {
            'order': idx, 'task': task, 'arm': arm, 'repeat': rep, 'run_id': rid,
            'nano': ac['nano'], 'variant': ac['variant'],
            'success': bool(s.get('success_proc')) and not s.get('timeout') and s.get('rc') == 0,
            'rc': s.get('rc'), 'timeout': s.get('timeout'),
            'quality_ok': sc.get('quality_ok'), 'quality_missing': sc.get('missing'),
            'wall_s': s.get('wall_s'), 'task_ttfct_ms': s.get('task_ttfct_ms'),
            'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
            'cached_tokens': s.get('cached_tokens'), 'completion_tokens': s.get('completion_tokens'),
            'list_cost_usd': s.get('list_cost_usd'),
            'tool_counts': s.get('tool_counts'), 'tool_profile': tp,
            'answer_excerpt': text[:300],
        }
        results.append(rec)
        (root / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print('RUN', idx, '/', len(order), json.dumps(
            {k: rec[k] for k in ('task', 'arm', 'repeat', 'success', 'quality_ok', 'wall_s',
                                 'model_calls', 'prompt_tokens', 'list_cost_usd')}, ensure_ascii=False),
            flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
