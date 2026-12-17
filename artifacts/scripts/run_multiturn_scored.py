#!/usr/bin/env python3
"""Run scored multi-turn scenarios in one resumed session per scenario+arm."""
import argparse, json, os, re, sqlite3, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state, lab_runner


def score(text, rubric):
    t = text or ''
    miss = []
    for pat in rubric.get('must_all', []):
        try:
            if not re.search(pat, t, re.I | re.S):
                miss.append('all:' + pat)
        except re.error:
            if pat.lower() not in t.lower(): miss.append('all:' + pat)
    anyp = rubric.get('must_any', [])
    if anyp:
        ok = False
        for pat in anyp:
            try:
                if re.search(pat, t, re.I | re.S): ok = True; break
            except re.error:
                if pat.lower() in t.lower(): ok = True; break
        if not ok: miss.append('any:' + '|'.join(anyp))
    if len(t.strip()) < int(rubric.get('min_chars', 0)):
        miss.append('min_chars:%s' % rubric.get('min_chars'))
    return not miss, miss


def session_ids():
    c = sqlite3.connect(f'file:{profile_state.PROFILE}/state.db?mode=ro', uri=True)
    x = [r[0] for r in c.execute('select id from sessions')]; c.close(); return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variants', default='D')
    ap.add_argument('--scenarios', default='multi_turn_briefing_switch')
    ap.add_argument('--phase', default='phase2-multiturn-scored')
    ap.add_argument('--snapshot', default='phase0-common')
    ap.add_argument('--timeout', type=int, default=240)
    a = ap.parse_args()
    sc = {s['name']: s for s in json.loads((LAB / 'tasks/multiturn_scenarios.json').read_text())}
    root = LAB / 'results' / a.phase
    root.mkdir(parents=True, exist_ok=True)
    for variant in [v.strip() for v in a.variants.split(',') if v.strip()]:
        for sname in [s.strip() for s in a.scenarios.split(',') if s.strip()]:
            scenario = sc[sname]
            profile_state.restore(a.snapshot)
            before = session_ids()
            sid = None
            out = {'variant': variant, 'scenario': sname, 'turns': []}
            prev_tools = {}
            for i, turn in enumerate(scenario['turns'], 1):
                rid = f'{a.phase}-{variant}-{sname}-t{i}'
                s = lab_runner.run_one(rid, turn['prompt'], variant, root, timeout=a.timeout,
                                       before_ids=(before if sid is None else ()), cache_nonce=f'{variant}-{sname}',
                                       resume_sid=sid)
                if sid is None:
                    sid = s.get('session_id')
                new_tools = {k: v - prev_tools.get(k, 0) for k, v in (s.get('tool_counts') or {}).items() if v - prev_tools.get(k, 0) > 0}
                prev_tools = dict(s.get('tool_counts') or {})
                text = (root / rid / 'stdout.txt').read_text()
                ok, miss = score(text, turn['rubric'])
                rec = {'turn': i, 'run_id': rid, 'session_id': sid, 'rc': s.get('rc'), 'wall_s': s.get('wall_s'),
                       'model_calls': s.get('model_calls'), 'prompt_tokens': s.get('prompt_tokens'),
                       'cached_tokens': s.get('cached_tokens'), 'list_cost_usd': s.get('list_cost_usd'),
                       'tools_this_turn': new_tools, 'quality_ok': ok, 'missing': miss,
                       'answer_excerpt': text[:300]}
                out['turns'].append(rec)
                print(variant, sname, 't%d' % i, 'q=' + str(ok), 'wall=' + str(s.get('wall_s')),
                      'calls=' + str(s.get('model_calls')), 'tools=' + json.dumps(new_tools), flush=True)
            out['all_quality_ok'] = all(t['quality_ok'] for t in out['turns'])
            out['session_id'] = sid
            out['total_cost_usd'] = round(sum(t['list_cost_usd'] or 0 for t in out['turns']), 8)
            out['total_wall_s'] = round(sum(t['wall_s'] or 0 for t in out['turns']), 2)
            (root / f'scored-{variant}-{sname}.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
            print('SUMMARY', variant, sname, out['all_quality_ok'], out['total_cost_usd'], out['total_wall_s'], flush=True)


if __name__ == '__main__':
    main()
