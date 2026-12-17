#!/usr/bin/env python3
"""Offline hybrid merge check: built-in + provider + MCP provenance/dedupe/conflict."""
import importlib.util
from pathlib import Path
LAB=Path('<AOA_LAB_ROOT>')
spec=importlib.util.spec_from_file_location('mp', LAB/'variants/lab_memory_policy.py'); mp=importlib.util.module_from_spec(spec); spec.loader.exec_module(mp)

def main():
    out=mp.merge_memory_sources([
        {'source':'builtin:USER.md','text':'FIX-42 prefers tea','key':'FIX-42.preference','value':'tea'},
        {'source':'provider:yantrikdb','text':'Testperson FIX-42 bevorzugt Tee','key':'FIX-42.preference','value':'tea'},
        {'source':'mcp:memory','text':'FIX-42 prefers coffee','key':'FIX-42.preference','value':'coffee'},
        {'source':'builtin:USER.md','text':'Stable identity: Vela'},
        {'source':'provider:yantrikdb','text':'Stable identity: Vela'},
    ])
    assert len(out['conflicts']) == 1 and out['conflicts'][0]['key'] == 'FIX-42.preference'
    assert len(out['duplicates']) >= 1
    assert any(b['text']=='Stable identity: Vela' and set(b['provenance'])=={'builtin:USER.md','provider:yantrikdb'} for b in out['blocks'])
    print('HYBRID_MERGE_TESTS_PASSED', len(out['blocks']), len(out['duplicates']), len(out['conflicts']))
if __name__=='__main__': main()
