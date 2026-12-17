#!/usr/bin/env python3
"""Phase 10a E10.1: review all 56 N3-shortened tool descriptions; measure N3b.

Reads the captured Phase-6 control/candidate requests (original descriptions), compares:
  v1 = Phase-9 rule (first sentence <=160 chars)       -> what Phase 9 used
  v3 = N3b (purpose sentence + all constraint/warning sentences, no cap) -> Phase 10a
Writes results/phase10a/n3_review.json + n3_review.md and runs a new probe
(results/phase10a-nanolize-probe.json) on both requests with env on/off.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PLUG = LAB / 'profile-home/plugins/lab-nanolize/__init__.py'
REQ_C = LAB / 'results/phase6-pilot/phase6-pilot-control-complex_engineering-r1/request-0005.json'
REQ_D = LAB / 'results/phase6-pilot/phase6-pilot-candidate-complex_engineering-r1/request-0005.json'
OUTDIR = LAB / 'results/phase10a'
OUT = OUTDIR / 'n3_review.json'
PROBE = LAB / 'results/phase10a-nanolize-probe.json'

CUE = re.compile(
    r"(?i)\b(requires?|must|never|only|before|first|instead|warning|overwrites|refus\w*|"
    r"truncat\w*|capped|persist\w*|not available|do not|don't|prefer|irreversible|permanent|"
    r"blocked|approval)\b")
CATS = {
    'precondition': re.compile(r"(?i)\b(requires?|only|before|first|not available|must)\b"),
    'safety': re.compile(r"(?i)\b(never|warning|overwrites|refus\w*|do not|don't|irreversible|permanent)\b"),
    'limit': re.compile(r"(?i)\b(truncat\w*|capped|limit\w*|max\w*)\b"),
    'workflow': re.compile(r"(?i)\b(instead|prefer|first|then|before)\b"),
}


def old_v1(d: str) -> str | None:
    d = (d or '').strip()
    if len(d) <= 160:
        return None
    cut = d.find('. ')
    first = d[:cut + 1] if cut != -1 else d
    if len(first) > 160:
        first = first[:157].rstrip() + '…'
    elif not first.endswith(('.', '…', '!', '?')):
        first += '.'
    return first if first != d else None


def sents(d: str):
    return [x for x in re.split(r'(?<=[.!?])\s+', (d or '').strip()) if x]


def load(nz_path=PLUG):
    spec = importlib.util.spec_from_file_location('lab_nanolize_p10', nz_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def params_hash(tools):
    h = hashlib.sha256()
    for t in tools or []:
        fn = (t or {}).get('function') or {}
        h.update(json.dumps({'name': fn.get('name'), 'parameters': fn.get('parameters')},
                            sort_keys=True).encode())
    return h.hexdigest()


def main() -> int:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    m = load()
    rc = json.loads(REQ_C.read_text()); rd = json.loads(REQ_D.read_text())
    tools = [t['function'] for t in rc['tools']]
    cand_names = {t['function']['name'] for t in rd['tools']}
    rows = []
    for fn in tools:
        name = fn.get('name'); d = fn.get('description') or ''
        v1 = old_v1(d)
        v3 = m._shorten_desc(d)
        orig_s = sents(d)
        v1_s = sents(v1) if v1 else orig_s
        v3_s = sents(v3) if v3 else orig_s
        lost_v1 = [x for x in orig_s if CUE.search(x) and x not in v1_s]
        lost_v3 = [x for x in orig_s if CUE.search(x) and x not in v3_s]
        cats = sorted({c for x in lost_v1 for c, rx in CATS.items() if rx.search(x)})
        rows.append({
            'name': name, 'in_candidate': name in cand_names,
            'orig_chars': len(d), 'v1_chars': len(v1) if v1 else len(d),
            'n3b_chars': len(v3) if v3 else len(d),
            'v1_lost_constraint_sentences': len(lost_v1),
            'v1_loss_categories': cats,
            'v1_verdict': 'lost_constraints' if lost_v1 else ('changed' if v1 else 'unchanged'),
            'n3b_lost_cue': len(lost_v3),
            'v1_text': v1, 'n3b_text': v3, 'orig_text': d,
        })
    changed = [r for r in rows if r['v1_chars'] != r['orig_chars']]
    summary = {
        'tools_total': len(rows),
        'v1_changed': len(changed),
        'v1_lost_constraints_tools': sum(1 for r in rows if r['v1_verdict'] == 'lost_constraints'),
        'v1_lost_constraints_names': [r['name'] for r in rows if r['v1_verdict'] == 'lost_constraints'],
        'n3b_changed': sum(1 for r in rows if r['n3b_chars'] != r['orig_chars']),
        'n3b_lost_cue_sentences': sum(r['n3b_lost_cue'] for r in rows),
        'orig_total_chars': sum(r['orig_chars'] for r in rows),
        'v1_total_chars': sum(r['v1_chars'] for r in rows),
        'n3b_total_chars': sum(r['n3b_chars'] for r in rows),
        'n3b_in_candidate': 0,  # filled below from the candidate request (clarify differs there)
        'max_n3b_chars': max(r['n3b_chars'] for r in rows),
    }
    cand_changed = []
    for t in rd['tools']:
        fn = t['function']; d = fn.get('description') or ''
        if m._shorten_desc(d):
            cand_changed.append(fn.get('name'))
    summary['n3b_in_candidate'] = len(cand_changed)
    summary['n3b_in_candidate_names'] = cand_changed
    (OUT).write_text(json.dumps({'summary': summary, 'tools': rows}, indent=1, ensure_ascii=False))
    lines = ['# N3 description review (Phase 10a)', '',
             f"- tools: {summary['tools_total']}; v1 changed: {summary['v1_changed']}; "
             f"v1 lost constraint sentences: {summary['v1_lost_constraints_tools']} tools",
             f"- N3b changed: {summary['n3b_changed']} (of which candidate-visible: {summary['n3b_in_candidate']} "
             f"including candidate-only clarify text); N3b dropped cue-sentences: {summary['n3b_lost_cue_sentences']} "
             f"(definitional: same cue regex as the rule — non-cue losses remain, see below)",
             f"- chars orig {summary['orig_total_chars']} → v1 {summary['v1_total_chars']} "
             f"({summary['v1_total_chars']-summary['orig_total_chars']}) → N3b {summary['n3b_total_chars']} "
             f"({summary['n3b_total_chars']-summary['orig_total_chars']})", '',
             '## v1 — first-sentence rule: tools that lost constraint sentences',
             '', '| tool | orig | v1 | lost categories |', '|---|---:|---:|---|']
    for r in rows:
        if r['v1_verdict'] == 'lost_constraints':
            lines.append(f"| {r['name']} | {r['orig_chars']} | {r['v1_chars']} | {','.join(r['v1_loss_categories'])} |")
    lines += ['', '## N3b — changed tools (purpose sentence + cue sentences, no cap)',
              '', '| tool | in_candidate | orig | N3b |', '|---|---|---:|---:|']
    for r in rows:
        if r['n3b_chars'] != r['orig_chars']:
            lines.append(f"| {r['name']} | {'yes' if r['in_candidate'] else '-'} | {r['orig_chars']} | {r['n3b_chars']} |")
    lines += ['', '## Candidate-visible N3b changes',
              ', '.join(summary.get('n3b_in_candidate_names') or []),
              '', '## Non-cue losses in N3b (helper review examples; not exhaustive)',
              '- kanban_complete: „At least one of summary or result is required."',
              "- read_file: „Cannot read images/binary\"", "- terminal: „Trust the result's cwd\"; „Health-check background servers separately\"",
              '- execute_code: „A timed-out or interrupted call loses that state."', '- browser_exec: „Screenshots are not attached."', '']
    (OUTDIR / 'n3_review.md').write_text('\n'.join(lines) + '\n')

    # probe N3b on both requests (env off no-op)
    os.environ.pop('LAB_NANOLIZE', None)
    noop = m._on_llm_request(request=copy.deepcopy(rc)) is None
    os.environ['LAB_NANOLIZE'] = '1'
    probe = {'noop_when_off': noop}
    for label, path in (('control', REQ_C), ('candidate', REQ_D)):
        req = json.loads(path.read_text())
        before_sys = sum(len(x.get('content') or '') for x in req['messages'] if x.get('role') == 'system')
        before_tools = len(json.dumps(req['tools']))
        ph = params_hash(req['tools'])
        w = m._on_llm_request(request=copy.deepcopy(req))
        out = w.get('request') if isinstance(w, dict) else None
        after_sys = sum(len(x.get('content') or '') for x in out['messages'] if x.get('role') == 'system')
        after_tools = len(json.dumps(out['tools']))
        md = max(len((t.get('function') or {}).get('description') or '') for t in out['tools'])
        probe[label] = {'sys_before': before_sys, 'sys_after': after_sys, 'sys_delta': after_sys - before_sys,
                        'tools_json_before': before_tools, 'tools_json_after': after_tools,
                        'tools_json_delta': after_tools - before_tools,
                        'params_hash_same': params_hash(out['tools']) == ph,
                        'max_desc_after': md,
                        'descs_changed': sum(1 for a, b in zip(req['tools'], out['tools'])
                                             if (a.get('function') or {}).get('description') != (b.get('function') or {}).get('description'))}
    PROBE.write_text(json.dumps(probe, indent=1, ensure_ascii=False))
    print(json.dumps(summary, ensure_ascii=False))
    print(json.dumps(probe, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
