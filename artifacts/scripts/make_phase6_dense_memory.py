#!/usr/bin/env python3
"""Build Phase-6 dense memory snapshot: phase4-common (FIX-42) + 240 distractor memories.
Lab-only; uses the isolated profile DBs. Does not touch production stores.
"""
import sys
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
sys.path.insert(0, str(LAB / 'profile-home/plugins/yantrikdb'))
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state
import yantrikdb as yp


def main():
    profile_state.restore('phase4-common')
    p = yp.YantrikDBMemoryProvider()
    p.initialize('phase6-dense-fixture', hermes_home=str(LAB / 'profile-home'), platform='cli',
                 agent_identity='default', agent_workspace='hermes')
    print('namespace', p._namespace, 'fallback', p._fallback_recall_namespaces(), flush=True)
    domains = ['work', 'preference', 'people', 'architecture', 'infrastructure']
    topics = ['Backup', 'Caching', 'Routing', 'Testdaten', 'Dokumentation', 'Deployment',
              'Monitoring', 'Lease', 'Skill-Katalog', 'Lesson']
    n = 0
    for i in range(1, 241):
        dom = domains[i % len(domains)]
        topic = topics[i % len(topics)]
        text = (f"Synthetischer Distraktor D-{i:03d}: {topic} betrifft Testperson T-{i:03d} "
                f"mit einer Routinepräferenz für Protokoll {i % 17}. "
                f"Quelle: synthetisches Phase-6-Fixture, kein Produktionsbezug.")
        p.handle_tool_call('yantrikdb_remember', {'text': text, 'domain': dom, 'importance': 0.3})
        n += 1
        if n % 60 == 0:
            print('inserted', n, flush=True)
    q = 'Erinnere dich an eine frühere Präferenz von Testperson FIX-42 aus dem Gedächtnis.'
    raw = p._recall_with_base_fallback(q, top_k=10)
    print('fixture recall top', len(raw), [(x.get('rid'), round(float(x.get('score') or 0), 4)) for x in raw[:3]], flush=True)
    p.shutdown()
    profile_state.snapshot('phase6-dense-memory')
    print('snapshot phase6-dense-memory created with', n, 'distractors')


if __name__ == '__main__':
    main()
