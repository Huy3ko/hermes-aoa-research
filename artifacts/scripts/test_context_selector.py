#!/usr/bin/env python3
"""Offline synthetic long-session tests for Phase 3 context selector (no model calls)."""
import copy, importlib.util, json, os, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
spec = importlib.util.spec_from_file_location('ctxsel', LAB / 'variants/phase3_context_selector.py')
cs = importlib.util.module_from_spec(spec); spec.loader.exec_module(cs)


def mk(role, content, **kw):
    d = {'role': role, 'content': content}; d.update(kw); return d


def synthetic_session(target_tokens):
    # system prefix kept fixed
    msgs = [mk('system', 'SYSTEM PREFIX — immutable identity and rules. ' + 'x' * 2000)]
    # pinned early messages
    msgs.append(mk('user', 'Korrektur: Die Zielgröße ist nicht 99, sondern 4711. Bitte merken.'))
    msgs.append(mk('assistant', 'Verstanden, ich merke die Korrektur: Zielgröße 4711.'))
    msgs.append(mk('user', 'Entschieden: Wir verwenden den festen Prefix und volatile Inhalte nur am Ende.'))
    msgs.append(mk('user', 'Quelle: fixture://long-session/record-17 (Provenance für die spätere Antwort).'))
    # tool-call group with matching tool result
    msgs.append(mk('assistant', '', tool_calls=[{'id': 'call_fix_1', 'type': 'function', 'function': {'name': 'read_file', 'arguments': '{"path": "fixtures/engineering/context_engine_fixture.py"}'}}]))
    msgs.append(mk('tool', 'FIXTURE TOOL RESULT: select_context returns None; cache-stable prefix.', tool_call_id='call_fix_1', name='read_file'))
    # target fact in middle, not pinned by keyword
    filler = ('Filler discussion about unrelated scheduling, weather, inventories, and routine status. ' * 16)
    i = 0
    while True:
        cur = sum(cs.estimate_tokens(m) for m in msgs)
        if cur >= target_tokens:
            break
        if i == 120:
            msgs.append(mk('user', 'Der Ziel-Fakt lautet 4711 und stammt aus dem letzten Abgleich.'))
            msgs.append(mk('assistant', 'Notiert: Ziel-Fakt 4711.'))
        msgs.append(mk('user' if i % 2 == 0 else 'assistant', f'Turn {i}. ' + filler))
        i += 1
    # recent turns
    msgs.append(mk('user', 'Aktuelle Aufgabe: Prüfe den Ziel-Fakt und nenne die Zahl. Bleibe beim Thema.'))
    msgs.append(mk('assistant', 'Ich prüfe den Ziel-Fakt und die Korrektur.'))
    msgs.append(mk('user', 'Wie lautet der Ziel-Fakt? Nenne auch die Korrektur und die Quelle.'))
    return msgs


def check(selected, original, pinned_texts, target_text=None):
    assert selected, 'empty'
    # system prefix identity
    assert selected[0]['content'] == original[0]['content']
    # subsequence of original (by identity/index)
    idx_map = {id(m): i for i, m in enumerate(original)}
    inds = [idx_map[id(m)] for m in selected]
    assert inds == sorted(inds), 'not chronological'
    # no orphan tool message: any selected tool must have its assistant parent immediately before within selected block
    for j, m in enumerate(selected):
        if m.get('role') == 'tool':
            # find owner before
            assert j > 0, 'tool at start'
            k = j - 1
            while k >= 0 and selected[k].get('role') == 'tool': k -= 1
            assert k >= 0 and selected[k].get('role') == 'assistant' and selected[k].get('tool_calls'), 'orphan tool'
    text = '\n'.join(str(m.get('content') or '') for m in selected)
    for pt in pinned_texts:
        assert pt in text, f'missing pinned: {pt}'
    if target_text is not None:
        assert target_text in text, 'missing target fact'


def main():
    results = []
    for size in (50000, 100000, 250000, 500000):
        orig = synthetic_session(size)
        snapshot = copy.deepcopy(orig)
        t0 = time.time()
        sel = cs.select(orig, incoming_message=orig[-1], budget_tokens=1000000)
        dt = (time.time() - t0) * 1000
        stats = cs.selection_stats(orig, sel)
        check(sel, orig, ['Korrektur: Die Zielgröße', 'Entschieden: Wir verwenden', 'Quelle: fixture://long-session/record-17',
                          'Aktuelle Aufgabe: Prüfe den Ziel-Fakt'], 'Der Ziel-Fakt lautet 4711')
        assert orig == snapshot, 'input mutated'
        # completion query should shrink further and still keep pinned corrections/decisions/provenance
        comp_msg = mk('user', 'Danke, die Aufgabe ist abgeschlossen.')
        sel_c = cs.select(orig, incoming_message=comp_msg, budget_tokens=1000000)
        stats_c = cs.selection_stats(orig, sel_c)
        check(sel_c, orig, ['Korrektur: Die Zielgröße', 'Entschieden: Wir verwenden', 'Quelle: fixture://long-session/record-17'], None)
        # completion may omit target fact; check() asserts prefix, chronology and tool pairing
        # expand query
        exp_msg = mk('user', 'Bitte erweitere den Kontext und zeige alle Details zur bisherigen Sitzung.')
        sel_e = cs.select(orig, incoming_message=exp_msg, budget_tokens=1000000)
        stats_e = cs.selection_stats(orig, sel_e)
        results.append({'size': size, 'default': stats, 'complete': stats_c, 'expand': stats_e, 'select_ms': round(dt, 1),
                        'default_reduction': round(1 - stats['after_tokens_est'] / stats['before_tokens_est'], 3),
                        'complete_reduction': round(1 - stats_c['after_tokens_est'] / stats_c['before_tokens_est'], 3)})
        print('SIZE', size, 'default', stats, 'complete', stats_c, 'expand', stats_e, 'ms', round(dt, 1))
    # regression: huge final user unit must not crowd out pinned corrections/decisions
    big = [mk('system', 'SYSTEM PREFIX'), mk('user', 'Korrektur: Ziel ist 4711.'),
           mk('user', 'Entschieden: Prefix bleibt stabil.'), mk('user', 'Quelle: fixture://x/1'),
           mk('user', 'Filler ' * 20000)]
    big.append(mk('user', 'Riesige letzte Nachricht: ' + ('x' * 100000)))
    sel_big = cs.select(big, incoming_message=big[-1], budget_tokens=1000000)
    btext = '\n'.join(str(m.get('content') or '') for m in sel_big)
    for pt in ['Korrektur: Ziel ist 4711.', 'Entschieden: Prefix bleibt stabil.', 'Quelle: fixture://x/1', 'Riesige letzte Nachricht']:
        assert pt in btext, 'oversized-final missed: ' + pt
    assert sel_big[-1] is big[-1]
    # budget branch: budget_tokens=20000 caps default target to 16000
    small = cs.select(orig, incoming_message=orig[-1], budget_tokens=20000)
    st_small = cs.selection_stats(orig, small)
    assert st_small['after_tokens_est'] <= 17000, st_small
    # later developer message must be kept
    dev = [mk('system', 'SYS')] + [mk('user' if i % 2 == 0 else 'assistant', 'filler ' * 3000) for i in range(20)] + [mk('developer', 'WICHTIGE ENTWICKLERREGEL'), mk('user', 'Frage?')]
    sel_dev = cs.select(dev, incoming_message=dev[-1], budget_tokens=1000000)
    assert any(m.get('content') == 'WICHTIGE ENTWICKLERREGEL' for m in sel_dev)
    # oversized mandatory beyond hard budget: fail open (None), never drop pinned context
    assert cs.select(big, incoming_message=big[-1], budget_tokens=20000) is None
    # retrieval tool call in recent request expands to 80k target
    base = synthetic_session(100000)
    base.append(mk('assistant', '', tool_calls=[{'id': 'call_r', 'type': 'function', 'function': {'name': 'lcm_grep', 'arguments': '{"query": "x"}'}}]))
    base.append(mk('tool', 'lcm_grep result: match in older history', tool_call_id='call_r', name='lcm_grep'))
    sel_ret = cs.select(base, incoming_message=base[-3] if base[-3].get('role') == 'user' else mk('user', 'Frage'), budget_tokens=1000000)
    assert sel_ret is not None
    st_ret = cs.selection_stats(base, sel_ret)
    assert st_ret['after_tokens_est'] > 33000, st_ret
    # English decision/open task protected
    en = [mk('system','SYS'), mk('user','Decision: keep prefix stable.'), mk('user','Open task: verify source.')]
    en += [mk('user' if i%2==0 else 'assistant','filler ' * 1200) for i in range(120)]
    en.append(mk('user','What did we decide and what is open?'))
    sel_en = cs.select(en, incoming_message=en[-1], budget_tokens=1000000)
    et = '\n'.join(str(m.get('content') or '') for m in sel_en)
    assert 'Decision: keep prefix stable.' in et and 'Open task: verify source.' in et
    # latest user question survives a huge tool-result tail
    tail = [mk('system','SYS'), mk('user','Korrektur: alt=' + 'x'*300000 + ' 4711')]
    tail += [mk('user' if i%2==0 else 'assistant','filler ' * 3000) for i in range(60)]
    tail += [mk('user','Die aktive Frage: ' + 'q'*90000)]
    tail.append(mk('assistant','',tool_calls=[{'id':'c1','type':'function','function':{'name':'tool_result_tail','arguments':'{}'}}]))
    tail.append(mk('tool','r'*70000,tool_call_id='c1',name='tool_result_tail'))
    sel_tail = cs.select(tail, incoming_message=tail[-1], budget_tokens=1000000)
    assert any(str(m.get('content') or '').startswith('Die aktive Frage:') for m in sel_tail), 'latest user question dropped'
    # user prose mentioning lcm_grep must not trigger expansion
    prose = synthetic_session(100000); prose[-1] = mk('user','Wie funktioniert lcm_grep?')
    sel_prose = cs.select(prose, incoming_message=prose[-1], budget_tokens=1000000)
    assert cs.selection_stats(prose, sel_prose)['after_tokens_est'] < 40000, 'prose triggered expand'
    # explicit expand overrides completion phrase
    both = synthetic_session(100000); both[-1] = mk('user','Fertig, aber zeige mir alle Details der gesamten Historie.')
    sel_both = cs.select(both, incoming_message=both[-1], budget_tokens=1000000)
    assert cs.selection_stats(both, sel_both)['after_tokens_est'] > 50000, 'explicit expand lost to completion'
    # English completion shrinks
    en_comp = synthetic_session(100000); en_comp[-1] = mk('user','The task is done.')
    sel_ec = cs.select(en_comp, incoming_message=en_comp[-1], budget_tokens=1000000)
    assert cs.selection_stats(en_comp, sel_ec)['after_tokens_est'] <= 17000, 'English completion did not shrink'
    # Spanish/French correction/open-task markers
    loc = [mk('system','SYS'), mk('user','Corrección: El valor es 8888.'), mk('user','Tarea abierta: revisar fuente.'), mk('user','Tâche ouverte: vérifier la source.'), mk('user','Tareas abiertas: dos.'), mk('user','Tâches ouvertes: deux.'), mk('user','Elementos de acción: tres.')]
    loc += [mk('user' if i%2==0 else 'assistant','filler ' * 1200) for i in range(120)]
    loc.append(mk('user','¿Qué está abierto?'))
    sel_loc = cs.select(loc, incoming_message=loc[-1], budget_tokens=1000000)
    lt = '\n'.join(str(m.get('content') or '') for m in sel_loc)
    for pt in ['Corrección: El valor es 8888.', 'Tarea abierta: revisar fuente.', 'Tâche ouverte: vérifier la source.', 'Tareas abiertas: dos.', 'Tâches ouvertes: deux.', 'Elementos de acción: tres.']:
        assert pt in lt, 'localized marker dropped: ' + pt
    print('extra_checks OK')
    out = LAB / 'results/phase3/selector-offline.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print('WROTE', out)


if __name__ == '__main__':
    main()
