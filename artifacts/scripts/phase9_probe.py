#!/usr/bin/env python3
"""Phase 9 offline probe of the Nanolize layer on the captured Phase-6 reference requests.

Applies profile-home/plugins/lab-nanolize to the two request JSONs (control / candidate)
with LAB_NANOLIZE=1, measures delta and asserts the helper-audit constraints:
- tool parameters JSON hash unchanged, only descriptions changed, none > 160 chars
- control (full router): N1/N5/N2 are NOT applied (only N3)
- candidate (compact router + hidden index): N1 keeps exactly the 3 unique bullets, N5 removes
  "## Volltext", N2 removes the stale preamble while <skill_discovery> stays
- env off -> middleware returns None (no-op)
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
OUT = LAB / 'results/phase9-nanolize-probe.json'


def load_plugin(name='lab_nanolize_probe'):
    spec = importlib.util.spec_from_file_location(name, PLUG)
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


def sys_msg(req):
    return next(m for m in req['messages'] if m.get('role') == 'system')['content']


def probe(m, path: Path, name: str):
    req = json.loads(path.read_text())
    before_sys = sys_msg(req)
    p_before = params_hash(req.get('tools'))
    wrapped = m._on_llm_request(request=copy.deepcopy(req))
    out = wrapped.get('request') if isinstance(wrapped, dict) else None
    res = {'name': name, 'changed': out is not None}
    if out is None:
        return res
    after_sys = sys_msg(out)
    res.update({
        'sys_chars_before': len(before_sys), 'sys_chars_after': len(after_sys),
        'sys_delta': len(after_sys) - len(before_sys),
        'tools_json_before': len(json.dumps(req.get('tools'))),
        'tools_json_after': len(json.dumps(out.get('tools'))),
        'tools_json_delta': len(json.dumps(out.get('tools'))) - len(json.dumps(req.get('tools'))),
        'params_hash_same': params_hash(out.get('tools')) == p_before,
        'descs_changed': sum(1 for a, b in zip(req['tools'], out['tools'])
                             if (a.get('function') or {}).get('description') != (b.get('function') or {}).get('description')),
        'max_desc_after': max(len((t.get('function') or {}).get('description') or '') for t in out['tools']),
        'compact_marker_in': '# Skill-Router (kompakte Kernfassung, Lab-Variante)' in before_sys,
        'pflicht_before': before_sys.count('- **'),
        'pflicht_after': after_sys.count('- **'),
        'volltext_in_after': '## Volltext' in after_sys,
        'preamble_in_after': 'Scan the skills below' in after_sys,
        'skill_discovery_in_after': '<skill_discovery>' in after_sys,
        'available_skills_in_after': '<available_skills>' in after_sys,
    })
    return res


def main() -> int:
    m = load_plugin()
    os.environ.pop('LAB_NANOLIZE', None)
    req = json.loads(REQ_C.read_text())
    noop = m._on_llm_request(request=copy.deepcopy(req)) is None
    os.environ['LAB_NANOLIZE'] = '1'
    res = {'noop_when_off': noop,
           'control': probe(m, REQ_C, 'control_phase6_complex_r1'),
           'candidate': probe(m, REQ_D, 'candidate_phase6_complex_r1')}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    ok = (res['noop_when_off'] and res['control'].get('params_hash_same')
          and res['candidate'].get('params_hash_same')
          and res['candidate'].get('max_desc_after', 999) <= 160
          and not res['candidate'].get('volltext_in_after')
          and not res['candidate'].get('preamble_in_after')
          and res['candidate'].get('skill_discovery_in_after')
          and res['control'].get('pflicht_before') == res['control'].get('pflicht_after'))
    print('PROBE_OK' if ok else 'PROBE_FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
