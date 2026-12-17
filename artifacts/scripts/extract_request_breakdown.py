#!/usr/bin/env python3
"""Summarize a captured serialized OpenAI request by component (evidence for Phase 0)."""
import json, re, sys, os
sys.path.insert(0, '<AOA_LAB_ROOT>/hermes-agent')
from agent.model_metadata import estimate_tokens_rough

def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts=[]
        for p in content:
            if isinstance(p, dict):
                parts.append(str(p.get('text') or p.get('content') or ''))
        return '\n'.join(parts)
    return str(content or '')

def analyze(path):
    d=json.load(open(path))
    msgs=d.get('messages') or []
    system_parts=[]; convo=[]
    for m in msgs:
        if m.get('role') == 'system':
            system_parts.append(text_of(m.get('content')))
        else:
            convo.append(m)
    system='\n'.join(system_parts)
    skills_m=re.search(r'<available_skills>.*?</available_skills>', system, re.S)
    skills=skills_m.group(0) if skills_m else ''
    router_m=re.search(r'# Skill-Router.*?(?=\n## Skills\n|\Z)', system, re.S)
    router=router_m.group(0) if router_m else ''
    tools=d.get('tools') or []
    tools_json=json.dumps(tools, ensure_ascii=False)
    convo_tokens=0
    for m in convo:
        t=estimate_tokens_rough(text_of(m.get('content')))
        if m.get('tool_calls'):
            t+=estimate_tokens_rough(json.dumps(m['tool_calls'], ensure_ascii=False))
        if m.get('reasoning_content'):
            t+=estimate_tokens_rough(str(m['reasoning_content']))
        convo_tokens+=t
    out={
        'file': path,
        'model': d.get('model'),
        'messages': len(msgs),
        'system_chars': len(system),
        'system_tokens_est': estimate_tokens_rough(system),
        'skills_index_chars': len(skills),
        'skills_index_tokens_est': estimate_tokens_rough(skills),
        'router_auto_block_chars': len(router),
        'router_auto_block_tokens_est': estimate_tokens_rough(router),
        'tools_count': len(tools),
        'tools_json_bytes': len(tools_json.encode()),
        'tools_tokens_est': estimate_tokens_rough(tools_json),
        'conversation_tokens_est': convo_tokens,
        'total_est': estimate_tokens_rough(system)+estimate_tokens_rough(tools_json)+convo_tokens,
        'stream': d.get('stream'),
    }
    return out
if __name__=='__main__':
    for p in sys.argv[1:]:
        print(json.dumps(analyze(p), ensure_ascii=False, indent=2))
