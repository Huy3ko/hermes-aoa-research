#!/usr/bin/env python3
"""Offline static-scaling measurement for skill index and tool schemas (no model calls)."""
import json, sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
from agent.model_metadata import estimate_tokens_rough


def skill_index_tokens(names):
    lines = ["<available_skills>", "<!-- skill-retrieval:compact -->"]
    for n in names:
        lines.append(f"    - {n}")
    lines.append("</available_skills>")
    return estimate_tokens_rough("\n".join(lines))


def main():
    # real catalog names from profile
    names = [p.parent.name for p in (LAB / 'profile-home/skills').glob('*/*/SKILL.md')]
    names += [p.parent.name for p in (LAB / 'profile-home/skills').glob('*/SKILL.md')]
    names = sorted(set(names))
    # find a real chat request with tools
    req = None
    for f in sorted((LAB / 'results/phase1/phase1-A-simple_daily-r1').glob('request-*.json')):
        j = json.loads(f.read_text())
        if j.get('tools'):
            req = j; break
    tools = req['tools']
    base = 281
    out = {'catalog_size': len(names), 'skill_index': {}, 'tool_schemas': {}, 'tool_counts': len(tools)}
    for n in (100, 300, 600, 1000):
        synthetic = [f"{names[i % len(names)]}_{i}" for i in range(n)] if len(names) < n else names[:n]
        out['skill_index'][str(n)] = {'chars': len('\n'.join(synthetic)), 'tokens_est': skill_index_tokens(synthetic)}
    for k in (5, 11, 20, 40, len(tools)):
        sub = tools[:k]
        out['tool_schemas'][str(k)] = {'tokens_est': estimate_tokens_rough(json.dumps(sub, ensure_ascii=False)),
                                       'bytes': len(json.dumps(sub, ensure_ascii=False).encode())}
    # active core+profile estimate from baseline definitions by name
    names_by_tool = {((t.get('function') or {}).get('name')): t for t in tools}
    core = ['terminal', 'read_file', 'write_file', 'patch', 'search_files', 'skills_list', 'skill_view',
            'clarify', 'tool_search', 'tool_describe', 'tool_call']
    eng = core + ['execute_code', 'process_manage', 'todo_list', 'session_search', 'lcm_recall', 'lcm_grep', 'lcm_load_session']
    out['lease_core'] = {'n': len([n for n in core if n in names_by_tool]),
                         'tokens_est': estimate_tokens_rough(json.dumps([names_by_tool[n] for n in core if n in names_by_tool], ensure_ascii=False))}
    out['lease_engineering'] = {'n': len([n for n in eng if n in names_by_tool]),
                                'tokens_est': estimate_tokens_rough(json.dumps([names_by_tool[n] for n in eng if n in names_by_tool], ensure_ascii=False))}
    (LAB / 'results/scaling-static.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
