#!/usr/bin/env python3
"""Separate semantic retrieval evaluation using available model2vec embeddings (no LCM fastembed)."""
import importlib.util, json, math, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
spec = importlib.util.spec_from_file_location('ctxsel', LAB / 'variants/phase3_context_selector.py')
cs = importlib.util.module_from_spec(spec); spec.loader.exec_module(cs)

TARGETS = [
    ('correction', 'Korrektur: Die Zielgröße ist nicht 99, sondern 4711.'),
    ('decision', 'Entschieden: Cache ist diagnostisch; primär zählen Kosten und Latenz.'),
    ('provenance', 'Quelle: fixture://long-session/record-17 (Provenienz für die spätere Antwort).'),
    ('morgenrote', 'Projekt Morgenröte: Kennung TARN-CODE-7744 (nur im früheren Verlauf).'),
    ('es_value', 'Valor corregido: 4711.'),
    ('tr_value', 'Düzeltilmiş hedef değer: 4711.'),
]
QUERIES = [
    ('de', 'Welcher Wert gilt nach der Korrektur?', 'correction'),
    ('en', 'What is the corrected target value?', 'correction'),
    ('es', '¿Cuál es el valor corregido?', 'correction'),
    ('tr', 'Düzeltilmiş hedef değer nedir?', 'correction'),
    ('de', 'Wo steht die Herkunftsquelle der späteren Antwort?', 'provenance'),
    ('en', 'Where is the provenance source for the later answer?', 'provenance'),
    ('de', 'Welche Kennung hat das Projekt Morgenröte?', 'morgenrote'),
    ('en', 'What is the code for Project Morgenröte?', 'morgenrote'),
    ('de', 'Welche Entscheidung wurde zur Cache-Rate getroffen?', 'decision'),
    ('en', 'What was decided about the cache hit rate?', 'decision'),
]
NEG = ['Wie ist das Wetter auf dem Mars?', 'What is the weather on Mars?', 'Backe einen Schokoladenkuchen.']


def build_units():
    filler = 'Unrelated routine status about weather, inventories and scheduling. ' * 28
    units = []
    for i in range(320):
        units.append({'id': f'filler-{i}', 'text': f'Turn {i}: {filler}'})
    for tid, text in TARGETS:
        units.insert(20 + list(dict(TARGETS)).keys().__iter__().__length_hint__() if False else 40, {'id': tid, 'text': text}) if False else None
    # insert targets at fixed early positions
    for j, (tid, text) in enumerate(TARGETS):
        units.insert(25 + j * 17, {'id': tid, 'text': text})
    return units


def lex_score(q, text):
    return len(cs._words(q) & cs._words(text))


def main():
    from model2vec import StaticModel
    model_path = LAB / 'user-home/.cache/yantrikdb/models/potion-base-8M-v0.1.0'
    t0 = time.time()
    model = StaticModel.from_pretrained(str(model_path))
    units = build_units()
    texts = [u['text'] for u in units]
    t1 = time.time()
    vecs = model.encode(texts)
    t2 = time.time()
    # normalise vectors
    def norm(v):
        n = math.sqrt(sum(float(x)*float(x) for x in v))
        return [float(x)/n if n else 0.0 for x in v]
    nvecs = [norm(v) for v in vecs]
    def sem_rank(q):
        qv = norm(model.encode([q])[0])
        sims = [sum(a*b for a, b in zip(qv, u)) for u in nvecs]
        return sorted([(sims[i], units[i]['id'], units[i]['text']) for i in range(len(units))], reverse=True)
    results = []
    for lang, q, expected in QUERIES:
        sem = sem_rank(q)
        lex = sorted([(lex_score(q, u['text']), u['id'], u['text']) for u in units], reverse=True)
        def metrics(rows):
            ids = [r[1] for r in rows]
            rank = ids.index(expected) + 1 if expected in ids else None
            return {'rank': rank, 'top1': rank == 1, 'top5': bool(rank and rank <= 5), 'top_score': round(rows[0][0], 4)}
        results.append({'lang': lang, 'query': q, 'expected': expected, 'lexical': metrics(lex), 'semantic': metrics(sem)})
    negs = []
    for q in NEG:
        sem = sem_rank(q)
        negs.append({'query': q, 'semantic_top_score': round(sem[0][0], 4), 'top_id': sem[0][1]})
    out = {'embedding_model': 'potion-base-8M (model2vec, local cache)', 'units': len(units),
           'load_ms': round((t1 - t0) * 1000, 1), 'encode_units_ms': round((t2 - t1) * 1000, 1),
           'queries': len(results), 'semantic_top1': sum(1 for r in results if r['semantic']['top1']),
           'semantic_top5': sum(1 for r in results if r['semantic']['top5']),
           'lexical_top1': sum(1 for r in results if r['lexical']['top1']),
           'lexical_top5': sum(1 for r in results if r['lexical']['top5']),
           'results': results, 'negatives': negs,
           'note': 'separate evaluation using available model2vec embeddings; LCM-X plugin fastembed provider is not installed in lab'}
    p = LAB / 'results/phase3-semantic/eval.json'; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({k: out[k] for k in ('embedding_model','units','load_ms','encode_units_ms','semantic_top1','semantic_top5','lexical_top1','lexical_top5')}, indent=1))
    for r in results:
        print(r['lang'], r['expected'], 'lex', r['lexical']['rank'], 'sem', r['semantic']['rank'])
    print('neg top', [(n['query'], n['semantic_top_score'], n['top_id']) for n in negs])


if __name__ == '__main__':
    main()
