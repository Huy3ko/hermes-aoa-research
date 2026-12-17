#!/usr/bin/env python3
"""Phase 10b: list every dropped sentence of the 30 N3b-shortened descriptions + D_safe probe.

Writes results/phase10b-n3-dropped.json (review evidence for N3B_REVIEW.md) and
results/phase10b-nanolize-probe.json (D_safe: nano with LAB_NANOLIZE_N3=0 -> N1/N2/N5 only).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
N3 = LAB / 'results/phase10a/n3_review.json'
OUT = LAB / 'results/phase10b-n3-dropped.json'
PROBE = LAB / 'results/phase10b-nanolize-probe.json'
REQ_C = LAB / 'results/phase6-pilot/phase6-pilot-control-complex_engineering-r1/request-0005.json'
REQ_D = LAB / 'results/phase6-pilot/phase6-pilot-candidate-complex_engineering-r1/request-0005.json'


def sents(x):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', (x or '').strip()) if s.strip()]


def load():
    spec = importlib.util.spec_from_file_location('nz10b', LAB / 'profile-home/plugins/lab-nanolize/__init__.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def probe(m, req, env):
    old = dict(os.environ)
    try:
        os.environ.pop('LAB_NANOLIZE', None); os.environ.pop('LAB_NANOLIZE_N3', None)
        os.environ.update(env)
        w = m._on_llm_request(request=copy.deepcopy(req))
        out = w.get('request') if isinstance(w, dict) else None
        base = req
        sys0 = sum(len(x.get('content') or '') for x in base['messages'] if x.get('role') == 'system')
        sys1 = sum(len(x.get('content') or '') for x in (out or base)['messages'] if x.get('role') == 'system')
        t0 = len(json.dumps(base.get('tools') or [])); t1 = len(json.dumps((out or base).get('tools') or []))
        md = max(len((t.get('function') or {}).get('description') or '') for t in (out or base)['tools'])
        return {'changed': out is not None, 'sys_delta': sys1 - sys0, 'tools_json_delta': t1 - t0,
                'max_desc': md, 'sys_after': sys1, 'tools_json_after': t1}
    finally:
        os.environ.clear(); os.environ.update(old)


def main():
    d = json.loads(N3.read_text())
    out = []
    for r in d['tools']:
        if r['n3b_chars'] == r['orig_chars']:
            continue
        kept = set(sents(r['n3b_text']))
        out.append({'name': r['name'], 'orig_chars': r['orig_chars'], 'n3b_chars': r['n3b_chars'],
                    'dropped': [s for s in sents(r['orig_text']) if s not in kept]})
    OUT.write_text(json.dumps({'tools': out}, indent=1, ensure_ascii=False))
    m = load()
    rc = json.loads(REQ_C.read_text()); rd = json.loads(REQ_D.read_text())
    pr = {
        'off': probe(m, rd, {}),
        'n3_only_control': probe(m, rc, {'LAB_NANOLIZE': '1'}),
        'n3_only_candidate': probe(m, rd, {'LAB_NANOLIZE': '1'}),
        'D_safe_control': probe(m, rc, {'LAB_NANOLIZE': '1', 'LAB_NANOLIZE_N3': '0'}),
        'D_safe_candidate': probe(m, rd, {'LAB_NANOLIZE': '1', 'LAB_NANOLIZE_N3': '0'}),
    }
    PROBE.write_text(json.dumps(pr, indent=1))
    print('dropped tools', len(out), 'dropped sentences', sum(len(x['dropped']) for x in out))
    print(json.dumps(pr, indent=1))


if __name__ == '__main__':
    main()
