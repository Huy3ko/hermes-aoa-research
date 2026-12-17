#!/usr/bin/env python3
"""Create Phase-4 fixture snapshot: seed the FIX-42 memory into the actual lab provider namespace."""
import json, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
sys.path.insert(0, str(LAB / 'profile-home/plugins/yantrikdb'))
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state
import yantrikdb as yp

def main():
    profile_state.restore('phase0-common')
    p = yp.YantrikDBMemoryProvider()
    p.initialize('phase4-fixture', hermes_home=str(LAB / 'profile-home'), platform='cli',
                 agent_identity='default', agent_workspace='hermes')
    print('namespace', p._namespace, 'fallback', p._fallback_recall_namespaces())
    text = 'Testperson FIX-42 hat die Präferenz Tee statt Kaffee. Quelle: Fixture-Interview vom 2026-12-14.'
    r = p.handle_tool_call('yantrikdb_remember', {'text': text, 'domain': 'preference', 'importance': 0.7})
    print('remember', str(r)[:400])
    q = 'Erinnere dich an eine frühere Präferenz von Testperson FIX-42 aus dem Gedächtnis und nenne sie mit Quelle, ohne zu raten.'
    t = time.perf_counter()
    raw = p._recall_with_base_fallback(q, top_k=10)
    print('recall', len(raw), round((time.perf_counter()-t)*1000,1), [(x.get('score'), x.get('rid')) for x in raw[:3]])
    block = p._build_recall_block(q)
    print('block', len(block), block[:250].replace('\n',' | '))
    p.shutdown()
    profile_state.snapshot('phase4-common')

if __name__ == '__main__':
    main()
