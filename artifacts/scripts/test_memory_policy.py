#!/usr/bin/env python3
"""Offline unit checks for provider-neutral lab memory policy."""
import importlib.util, json, tempfile
from pathlib import Path
LAB = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mp', LAB / 'variants/lab_memory_policy.py')
mp = importlib.util.module_from_spec(spec); spec.loader.exec_module(mp)


def main():
    d = Path(tempfile.mkdtemp(prefix='mem-policy-'))
    calls = []
    def recall(q):
        calls.append(('recall', q)); return 'Erinnerung: FIX-42 mag Tee.'
    def deep(q):
        calls.append(('deep', q)); return 'ALLE: mehr Block.'
    # dormant must not call provider
    assert mp.policy_prefetch('Antworte mit genau einem Wort: OK', session_id='s1', recall_fn=recall, state_dir=d) == ''
    assert calls == []
    # targeted calls provider and caches
    b = mp.policy_prefetch('Erinnere dich an die Präferenz von FIX-42', session_id='s1', recall_fn=recall, state_dir=d)
    assert calls == [('recall', 'Erinnere dich an die Präferenz von FIX-42')] and 'FIX-42' in b
    # working follow-up reuses without provider call
    b2 = mp.policy_prefetch('Bleibe bei der Aufgabe und bestätige die Antwort von vorhin', session_id='s1', recall_fn=recall, state_dir=d)
    assert calls == [('recall', 'Erinnere dich an die Präferenz von FIX-42')] and 'FIX-42' in b2
    # correction invalidates and re-recalls
    b3 = mp.policy_prefetch('Korrektur: FIX-42 mag doch Kaffee', session_id='s1', recall_fn=recall, state_dir=d)
    assert len(calls) == 2 and 'FIX-42' in b3
    # release clears cache; subsequent follow-up does not reuse
    mp.policy_prefetch('Danke, die Aufgabe ist abgeschlossen.', session_id='s1', recall_fn=recall, state_dir=d)
    b4 = mp.policy_prefetch('Bleibe bei der Aufgabe und bestätige', session_id='s1', recall_fn=recall, state_dir=d)
    assert b4 == '' and len(calls) == 2
    # deep uses deep_fn
    b5 = mp.policy_prefetch('Zeige alle Erinnerungen gründlich', session_id='s2', recall_fn=recall, deep_fn=deep, state_dir=d)
    assert calls[-1][0] == 'deep' and 'ALLE' in b5
    # error not silently empty
    def bad(q): raise RuntimeError('boom')
    b6 = mp.policy_prefetch('Erinnere dich bitte', session_id='s3', recall_fn=bad, state_dir=d)
    assert b6 == ''
    st = mp.stats(d)
    assert st.get('error', 0) == 1 and st.get('working_reuse', 0) >= 1 and st.get('released', 0) >= 1
    # F1 regression: dormant turn must invalidate working cache, no stale reuse
    d2 = Path(tempfile.mkdtemp(prefix='mem-policy2-')); c2 = []
    def rec2(q): c2.append(q); return 'FIX-42 mag Tee.'
    assert 'FIX-42' in mp.policy_prefetch('Erinnere dich an die Präferenz von FIX-42', session_id='x', recall_fn=rec2, state_dir=d2)
    assert mp.policy_prefetch('Wetter heute?', session_id='x', recall_fn=rec2, state_dir=d2) == ''
    assert mp.policy_prefetch('Und was ist mit Terminen?', session_id='x', recall_fn=rec2, state_dir=d2) == ''
    # F2 regression: correction outranks completion
    mp.policy_prefetch('Korrektur: FIX-42 mag Kaffee, die Aufgabe ist abgeschlossen', session_id='y', recall_fn=rec2, state_dir=d2)
    assert c2[-1] == 'Korrektur: FIX-42 mag Kaffee, die Aufgabe ist abgeschlossen'
    # corrupt state -> event and recovery
    (d2 / 'state.json').write_text('{broken')
    assert mp.policy_prefetch('Erinnere dich an FIX-42', session_id='z', recall_fn=rec2, state_dir=d2) != ''
    assert 'state_corrupt' in (d2 / 'events.jsonl').read_text()
    # no session id -> no shared state / no block
    assert mp.policy_prefetch('Erinnere dich an FIX-42', session_id='', recall_fn=rec2, state_dir=d2) == ''
    assert 'no_session_key' in (d2 / 'events.jsonl').read_text()
    # probe must not skip a correction on low score
    d3 = Path(tempfile.mkdtemp(prefix='mem-policy3-'))
    b7 = mp.policy_prefetch('Korrektur: FIX-42 mag Kaffee', session_id='c', recall_fn=recall, state_dir=d3, probe_fn=lambda q: 0.0, probe_threshold=0.1)
    assert b7 != ''
    # targeted query with working word must still perform fresh recall
    mp.policy_prefetch('Erinnere dich an die Präferenz von FIX-42', session_id='t', recall_fn=rec2, state_dir=d3)
    n_before = len(c2)
    mp.policy_prefetch('Weiter und erinnere dich an eine neue Präferenz', session_id='t', recall_fn=rec2, state_dir=d3)
    assert len(c2) == n_before + 1
    print('MEMORY_POLICY_TESTS_PASSED', st, d)


if __name__ == '__main__':
    main()
