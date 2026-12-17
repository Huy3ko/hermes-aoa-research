#!/usr/bin/env python3
"""Phase 10b rollback drill: enable D_safe via a pilot switch, then roll back to A_ref
and measure the actual time from flip to the first confirmed baseline request (plus soft
rollback D_safe -> C_full = Nanolize off). Lab-only; one task (simple_daily) per step.

Switch file: work/phase10b/pilot-switch.json {"arm": "..."} (no persistent profile write;
the lab runner reads it for the next run — this is how the lab toggles a pilot arm).
Result: results/phase10b-rollback.json
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import lab_runner, profile_state, score as scorer  # noqa: E402
import phase9_nanolize  # noqa: E402

OUT = LAB / 'results/phase10b-rollback.json'
RESULTS = LAB / 'results/phase10b-rollback-runs'
SWITCH = LAB / 'work/phase10b/pilot-switch.json'
TASKS = json.loads((LAB / 'tasks/tasks.json').read_text())
RUBRIC = json.loads((LAB / 'tasks/rubric_phase10b.json').read_text())
ARMS = {
    'A_ref': {'variant': 'A', 'ctx': False, 'mem': 'off', 'nano': False, 'env': {}},
    'C_full': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': False, 'env': {}},
    'D_safe': {'variant': 'D', 'ctx': True, 'mem': 'adaptive', 'nano': True,
               'env': {'LAB_NANOLIZE_N3': '0'}},
}


def set_switch(arm):
    SWITCH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SWITCH.with_suffix('.tmp')
    tmp.write_text(json.dumps({'arm': arm}))
    os.replace(tmp, SWITCH)
    return time.time()


def first_model_request(d: Path):
    best = None
    for f in sorted(d.glob('request-*.json')):
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        if isinstance(j, dict) and j.get('model') and j.get('messages'):
            if best is None or f.stat().st_mtime < best[0]:
                best = (f.stat().st_mtime, f, j)
    return best


def run_arm(arm, rid, t_flip=0.0):
    ac = ARMS[arm]
    profile_state.restore('phase4-common')
    extra = ({**phase9_nanolize.env_for(ac['variant']), **ac.get('env', {})} if ac['nano'] else ac.get('env')) or None
    s = lab_runner.run_one(rid, TASKS['simple_daily'], ac['variant'], RESULTS, timeout=300,
                           cache_nonce=f'p10b-rb-{arm}', context_selection=ac['ctx'],
                           memory_policy=ac['mem'], delegation=False, child_aoa=False,
                           config_override='config_base.before-phase5.yaml', extra_env=extra)
    text = (RESULTS / rid / 'stdout.txt').read_text() if (RESULTS / rid / 'stdout.txt').exists() else ''
    sc = scorer.score_stdout(text, RUBRIC['simple_daily'], s.get('tool_counts'))
    fmr = first_model_request(RESULTS / rid)
    tools_n = len(fmr[2].get('tools') or []) if fmr else None
    sys_chars = sum(len(m.get('content') or '') for m in fmr[2].get('messages', [])
                    if m.get('role') == 'system') if fmr else None
    tools_json = len(json.dumps(fmr[2].get('tools') or [])) if fmr else None
    meta_pt = None
    for m in sorted((RESULTS / rid).glob('meta-*.json')):
        try:
            u = (json.loads(m.read_text()).get('usage') or {})
        except Exception:
            continue
        if u.get('prompt_tokens'):
            meta_pt = u['prompt_tokens']; break
    return {
        'arm': arm, 'run_id': rid, 'rc': s.get('rc'), 'success_proc': s.get('success_proc'),
        'timeout': s.get('timeout'), 'quality_ok': sc.get('quality_ok'), 'wall_s': s.get('wall_s'),
        'tools': tools_n, 'sys_chars': sys_chars, 'tools_json': tools_json,
        'first_prompt_tokens': meta_pt,
        'first_request_after_flip_s': round(fmr[0] - t_flip, 2) if (fmr and t_flip) else None,
        'baseline_match': bool(tools_n == 61 and meta_pt and 60000 <= meta_pt <= 64000) if fmr else None,
    }


def run_from_switch(rid, t_flip=0.0):
    """Read the arm from the switch file (wired path: the runner follows the switch)."""
    arm = json.loads(SWITCH.read_text())['arm']
    return run_arm(arm, rid, t_flip)


def _sha(p: Path):
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def main() -> int:
    res = {'meta': {'task': 'simple_daily', 'model': 'deepseek-v4.1-flash',
                    'note': 'switch file work/phase10b/pilot-switch.json; no persistent profile changes'},
           'steps': []}
    SWITCH.parent.mkdir(parents=True, exist_ok=True)
    SWITCH.unlink(missing_ok=True)
    before = {'soul': _sha(LAB / 'profile-home/SOUL.md'),
              'plugin': _sha(LAB / 'profile-home/plugins/lab-nanolize/__init__.py')}
    # 1. enable pilot arm D_safe (write switch, then the runner reads it)
    t_enable = set_switch('D_safe')
    r1 = run_from_switch('phase10b-rb-001-D_safe-enable')
    r1['switch_to_run_s'] = round(time.time() - t_enable, 2)
    res['steps'].append(r1)
    # 2. full rollback D_safe -> A_ref, measure flip -> first baseline-confirmed request
    t_flip = set_switch('A_ref')
    r2 = run_from_switch('phase10b-rb-002-A_ref-rollback', t_flip)
    res['steps'].append(r2)
    res['full_rollback'] = {
        'from': 'D_safe', 'to': 'A_ref', 'flip_to_first_baseline_request_s': r2['first_request_after_flip_s'],
        'flip_to_run_end_s': round(time.time() - t_flip, 2),
        'baseline_confirmed': bool(r2['baseline_match']) and bool(r2['quality_ok']) and bool(r2['success_proc']),
        'tools_before': r1['tools'], 'tools_after': r2['tools'],
        'first_prompt_before': r1['first_prompt_tokens'], 'first_prompt_after': r2['first_prompt_tokens'],
    }
    # 3. soft rollback D_safe -> C_full (Nanolize off, AOA stays): flip + run
    t_soft = set_switch('C_full')
    r3 = run_from_switch('phase10b-rb-003-C_full-soft-rollback', t_soft)
    res['steps'].append(r3)
    res['soft_rollback'] = {
        'from': 'D_safe', 'to': 'C_full', 'flip_to_first_request_s': r3['first_request_after_flip_s'],
        'baseline_match_sys': r3['sys_chars'], 'tools': r3['tools'],
        'first_prompt_tokens': r3['first_prompt_tokens'],
        'verified': bool(r3['quality_ok']) and bool(r3['success_proc']) and r3.get('tools') == 14
                    and 24900 <= (r3.get('sys_chars') or 0) <= 25200,
        'verified_criterion': 'quality_ok + success + tools==14 + 24900<=sys_chars<=25200 (nonce length varies)',
    }
    # 4. residuals: switch removed (pilot stopped = switch file deleted -> default A_ref in run_phase10b?)
    SWITCH.unlink(missing_ok=True)
    after = {'soul': _sha(LAB / 'profile-home/SOUL.md'),
             'plugin': _sha(LAB / 'profile-home/plugins/lab-nanolize/__init__.py')}
    res['residuals'] = {
        'switch_file_removed': not SWITCH.exists(),
        'dispatch_policy_absent': not (LAB / 'profile-home/lab-dispatch-policy.json').exists(),
        'soul_hash_unchanged': before['soul'] == after['soul'],
        'nanolize_plugin_hash_unchanged': before['plugin'] == after['plugin'],
        'note': 'Switch is read by run_from_switch; arm env applies per run only. Hashes measured before/after. '
                'Memory/store state not overwritten by the switch (snapshot restore per run is the lab isolation).',
    }
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: res[k] for k in ('full_rollback', 'soft_rollback', 'residuals')}, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
