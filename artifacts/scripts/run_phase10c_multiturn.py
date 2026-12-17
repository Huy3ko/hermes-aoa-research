#!/usr/bin/env python3
"""Phase 10c multi-turn validation: realistic anonymized conversation scenarios.

Scenarios in tasks/tasks_phase10c_multiturn.json: topic switches, parallel threads, interruption
with a gap session then resume (same session id), wrong-path correction/recovery. Arms A_ref,
C_full, D_safe (phase 10b configs). Every scored turn is rubric-checked; session continuity ids and
tool profile are recorded. Results: results/<phase>/results.json.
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
import lab_runner, profile_state, score as scorer, phase9_nanolize  # noqa: E402

ARM_CFG = {
    'A_ref': {'variant': 'A', 'ctx': False, 'mem': 'off', 'nano': False, 'env': {}},
    'C_full': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': False, 'env': {}},
    'D_safe': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': True, 'env': {'LAB_NANOLIZE_N3': '0'}},
}


def tool_profile_for(session_id):
    out = {'tool_msgs': 0, 'tool_errors': 0, 'tool_error_names': {}, 'policy_blocked': 0,
           'max_consecutive_same_tool': 0}
    if not session_id:
        return out
    con = sqlite3.connect(f"file:{PROFILE/'state.db'}?mode=ro", uri=True)
    try:
        rows = con.execute("select role, tool_name, content from messages where session_id=? order by rowid",
                           (session_id,)).fetchall()
    finally:
        con.close()
    last = None; run = 0
    for role, tool, content in rows:
        if role != 'tool':
            continue
        out['tool_msgs'] += 1
        t = content or ''
        low = t[:400].lower()
        if '"error"' in low or t.lstrip().startswith('error') or 'traceback' in low[:200]:
            out['tool_errors'] += 1; out['tool_error_names'][tool or '?'] = out['tool_error_names'].get(tool or '?', 0) + 1
        if ('not allowed' in low or 'not permitted' in low or 'dispatch-allowlist' in low):
            out['policy_blocked'] += 1
        run = run + 1 if tool and tool == last else (1 if tool else 0)
        last = tool
        out['max_consecutive_same_tool'] = max(out['max_consecutive_same_tool'], run)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', default='phase10c-multiturn')
    ap.add_argument('--arms', default='A_ref,C_full,D_safe')
    ap.add_argument('--seed', type=int, default=20261217)
    ap.add_argument('--timeout', type=int, default=420)
    ap.add_argument('--tasks-file', default='tasks/tasks_phase10c_multiturn.json')
    ap.add_argument('--snapshot', default='phase4-common')
    a = ap.parse_args()
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    scenarios = json.loads((LAB / a.tasks_file).read_text())
    arms = [x.strip() for x in a.arms.split(',') if x.strip()]
    order = [(arm, s['name']) for arm in arms for s in scenarios]
    random.Random(a.seed).shuffle(order)
    results = []
    for idx, (arm, scen_name) in enumerate(order, 1):
        scen = next(s for s in scenarios if s['name'] == scen_name)
        ac = ARM_CFG[arm]
        profile_state.restore(a.snapshot)
        sid = None
        rec = {'order': idx, 'arm': arm, 'scenario': scen_name, 'steps': []}
        turn_no = 0
        for st in scen['steps']:
            kind = st.get('kind', 'turn')
            if kind == 'gap':
                rid = f'{a.phase}-{arm}-{scen_name}-gap'
                s = lab_runner.run_one(rid, st['prompt'], ac['variant'], root, timeout=a.timeout,
                                       cache_nonce=f'p10c-{scen_name}-{arm}-gap',
                                       context_selection=ac['ctx'], memory_policy=ac['mem'],
                                       delegation=False, child_aoa=False,
                                       config_override='config_base.before-phase5.yaml',
                                       extra_env=({**phase9_nanolize.env_for(ac['variant']), **ac.get('env', {})}
                                                  if ac['nano'] else ac.get('env')) or None)
                gap_sid = s.get('session_id')
                rec['gap'] = {'run_id': rid, 'session_id': gap_sid,
                              'separate_from_main': bool(gap_sid and sid and gap_sid != sid),
                              'success': bool(s.get('success_proc')), 'wall_s': s.get('wall_s')}
                continue
            turn_no += 1
            rid = f'{a.phase}-{arm}-{scen_name}-t{turn_no}'
            before = [] if sid else []
            s = lab_runner.run_one(rid, st['prompt'], ac['variant'], root, timeout=a.timeout,
                                   cache_nonce=f'p10c-{scen_name}-{arm}-t{turn_no}',
                                   resume_sid=sid, before_ids=before,
                                   context_selection=ac['ctx'], memory_policy=ac['mem'],
                                   delegation=False, child_aoa=False,
                                   config_override='config_base.before-phase5.yaml',
                                   extra_env=({**phase9_nanolize.env_for(ac['variant']), **ac.get('env', {})}
                                              if ac['nano'] else ac.get('env')) or None)
            if sid is None:
                sid = s.get('session_id')
            text = (root / rid / 'stdout.txt').read_text() if (root / rid / 'stdout.txt').exists() else ''
            sc = scorer.score_stdout(text, st.get('rubric') or {}, s.get('tool_counts'))
            step = {'turn': turn_no, 'run_id': rid, 'session_id': s.get('session_id'),
                    'same_session': bool(s.get('session_id') == sid),
                    'success': bool(s.get('success_proc')) and not s.get('timeout') and s.get('rc') == 0,
                    'timeout': s.get('timeout'), 'quality_ok': sc.get('quality_ok'),
                    'quality_missing': sc.get('missing'), 'wall_s': s.get('wall_s'),
                    'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
                    'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
                    'tool_counts': s.get('tool_counts'), 'answer_excerpt': text[:300]}
            rec['steps'].append(step)
            print('STEP', idx, '/', len(order), arm, scen_name, turn_no, json.dumps(
                {k: step[k] for k in ('success', 'quality_ok', 'quality_missing', 'wall_s',
                                      'model_calls', 'prompt_tokens', 'list_cost_usd')}, ensure_ascii=False), flush=True)
        rec['session_id'] = sid
        rec['tool_profile'] = tool_profile_for(sid)
        turns = rec['steps']
        rec['all_success'] = all(t['success'] for t in turns)
        rec['all_quality'] = all(t['quality_ok'] for t in turns)
        rec['cost_sum'] = round(sum(t.get('list_cost_usd') or 0 for t in turns), 6)
        rec['turns_ok'] = sum(1 for t in turns if t['quality_ok'])
        rec['turn_total'] = len(turns)
        results.append(rec)
        (root / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
