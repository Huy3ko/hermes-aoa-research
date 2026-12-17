#!/usr/bin/env python3
"""Deterministic fixture-rubric scoring for lab task outputs."""
import json, re, sys
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')


def check(text, rule, tools):
    missing = []
    for pat in rule.get('required_all', []):
        if not re.search(pat, text):
            missing.append(pat)
    for key in ('required_any', 'required_any_2'):
        pats = rule.get(key)
        if pats and not any(re.search(p, text) for p in pats):
            missing.append('ANY:' + '|'.join(pats))
    if len(text.strip()) < int(rule.get('min_chars', 0)):
        missing.append(f"min_chars:{rule.get('min_chars')}")
    for t in rule.get('expected_tools', []):
        if not (tools or {}).get(t):
            missing.append(f"tool:{t}")
    exp_any = rule.get('expected_tools_any')
    if exp_any and not any((tools or {}).get(t) for t in exp_any):
        missing.append('tool_any:' + '|'.join(exp_any))
    return missing


def score_stdout(text, rule, tools=None):
    missing = check(text or '', rule, tools or {})
    return {'quality_ok': not missing, 'missing': missing, 'max_score': rule.get('max_score', 4)}


if __name__ == '__main__':
    task = sys.argv[1]
    out = Path(sys.argv[2]).read_text() if len(sys.argv) > 2 else sys.stdin.read()
    rubric = json.loads((LAB / 'tasks/rubric.json').read_text())
    print(json.dumps(score_stdout(out, rubric[task]), ensure_ascii=False))
