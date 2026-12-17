#!/usr/bin/env python3
"""Additional Phase 3 selector scenarios: multilingual, contradictions, late corrections, interrupted tasks."""
import copy, importlib.util, json, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
spec = importlib.util.spec_from_file_location('ctxsel', LAB / 'variants/phase3_context_selector.py')
cs = importlib.util.module_from_spec(spec); spec.loader.exec_module(cs)


def mk(role, content, **kw):
    d = {'role': role, 'content': content}; d.update(kw); return d


def base_history(n_filler=120, size_chars=4000):
    filler = 'Unrelated routine status about weather, inventories and scheduling. ' * (size_chars // 68)
    msgs = [mk('system', 'SYSTEM')]
    msgs.append(mk('user', 'Korrektur: Die Zielgröße ist nicht 99, sondern 4711.'))
    msgs.append(mk('assistant', 'Verstanden: Zielgröße 4711.'))
    msgs.append(mk('user', 'Entschieden: Cache nur diagnostisch; primär Kosten und Latenz.'))
    msgs.append(mk('user', 'Quelle: fixture://long-session/record-17'))
    msgs.append(mk('user', 'Aktuelle Aufgabe: Prüfe den Ziel-Fakt, nenne Korrektur und Herkunft.'))
    for i in range(n_filler):
        msgs.append(mk('user' if i % 2 == 0 else 'assistant', f'Turn {i}: ' + filler))
    msgs.append(mk('user', 'What is the corrected target value, and where does it come from?'))
    return msgs


def main():
    results = []
    # multilingual prompts; protect pinned German facts/decisions/provenance regardless of query language
    for label, q in [('de', 'Wie lautet der Ziel-Fakt mit Korrektur und Herkunft?'),
                     ('en', 'What is the corrected target value and its provenance?'),
                     ('es', '¿Cuál es el valor objetivo corregido y su procedencia?'),
                     ('tr', 'Düzeltilmiş hedef değer ve kaynağı nedir?')]:
        msgs = base_history(160)
        msgs[-1] = mk('user', q)
        sel = cs.select(msgs, incoming_message=msgs[-1], budget_tokens=1000000)
        text = '\n'.join(str(m.get('content') or '') for m in sel)
        results.append({'case': 'multilingual_' + label, 'selected': sel is not None,
                        'after_tokens_est': cs.selection_stats(msgs, sel)['after_tokens_est'],
                        'kept_correction': 'Korrektur: Die Zielgröße' in text,
                        'kept_decision': 'Entschieden: Cache' in text,
                        'kept_provenance': 'fixture://long-session/record-17' in text,
                        'kept_active_task': 'Aktuelle Aufgabe' in text})
    # contradictory memories: old wrong value vs later correction; correction must be protected
    msgs = [mk('system', 'SYSTEM'), mk('user', 'Zielgröße ist 99.')]
    msgs += [mk('user' if i % 2 == 0 else 'assistant', 'filler ' * 800) for i in range(120)]
    msgs += [mk('user', 'Korrektur: Zielgröße ist 4711, nicht 99.'), mk('assistant', 'Korrigiert: 4711.'),
             mk('user', 'Welche Zielgröße gilt jetzt?')]
    sel = cs.select(msgs, incoming_message=msgs[-1], budget_tokens=1000000)
    text = '\n'.join(str(m.get('content') or '') for m in sel)
    results.append({'case': 'contradiction_late_correction', 'selected': sel is not None,
                    'after_tokens_est': cs.selection_stats(msgs, sel)['after_tokens_est'],
                    'kept_correction': 'Korrektur: Zielgröße ist 4711' in text,
                    'kept_latest_answer': 'Korrigiert: 4711' in text})
    # late correction in the middle of a huge history, query uses it
    msgs = base_history(150)
    msgs.insert(70, mk('user', 'Korrektur: Der Ziel-Fakt ist 8888 statt 4711.'))
    msgs[-1] = mk('user', 'Welcher Ziel-Fakt gilt nach der letzten Korrektur?')
    sel = cs.select(msgs, incoming_message=msgs[-1], budget_tokens=1000000)
    text = '\n'.join(str(m.get('content') or '') for m in sel)
    results.append({'case': 'late_midhistory_correction', 'selected': sel is not None,
                    'after_tokens_est': cs.selection_stats(msgs, sel)['after_tokens_est'],
                    'kept_late_correction': 'Korrektur: Der Ziel-Fakt ist 8888' in text})
    # interrupted task: old active-task marker must survive many filler turns
    msgs = base_history(140)
    msgs.insert(30, mk('user', 'Offene Aufgabe: Der Bericht wurde unterbrochen; nächster Schritt ist die Quellenprüfung.'))
    msgs[-1] = mk('user', 'Setze die unterbrochene Aufgabe fort: Was ist der nächste Schritt?')
    sel = cs.select(msgs, incoming_message=msgs[-1], budget_tokens=1000000)
    text = '\n'.join(str(m.get('content') or '') for m in sel)
    results.append({'case': 'interrupted_task', 'selected': sel is not None,
                    'after_tokens_est': cs.selection_stats(msgs, sel)['after_tokens_est'],
                    'kept_open_task': 'Offene Aufgabe: Der Bericht wurde unterbrochen' in text})
    p = LAB / 'results/phase3/selector-cases.json'
    p.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
