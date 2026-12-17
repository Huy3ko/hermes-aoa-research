#!/usr/bin/env python3
"""Direct E4.2 diagnosis: identical queries through auto prefetch vs explicit tool recall.
Run with a clean environment (no production YANTRIKDB_* variables) and lab profile paths.
"""
import json, os, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
sys.path.insert(0, str(LAB / 'profile-home/plugins/yantrikdb'))
sys.path.insert(0, str(LAB / 'scripts'))
import profile_state
import yantrikdb as yp

OUT = LAB / 'results/phase4-e42'; OUT.mkdir(parents=True, exist_ok=True)


def brief_hits(hits):
    out = []
    for i, r in enumerate(hits or []):
        out.append({'rank': i + 1, 'rid': r.get('rid'), 'score': r.get('score'),
                    'namespace': r.get('namespace'), 'text': str(r.get('text') or '')[:120]})
    return out


def main():
    profile_state.restore(os.environ.get('LAB_SNAPSHOT','phase4-common'))
    p = yp.YantrikDBMemoryProvider()
    p.initialize('diag-e42', hermes_home=str(LAB / 'profile-home'), platform='cli',
                 agent_identity='default', agent_workspace='hermes')
    cfg = p._config
    out = {'namespace': p._namespace, 'base_namespace': p._base_namespace,
           'fallback_namespaces': p._fallback_recall_namespaces(),
           'config': {'auto_recall_min_score': cfg.auto_recall_min_score,
                      'auto_recall_token_budget': cfg.auto_recall_token_budget,
                      'auto_recall_deadline_ms': cfg.auto_recall_deadline_ms,
                      'top_k': cfg.top_k, 'recall_rerank': cfg.recall_rerank}}
    queries = {
        'original_user': 'Erinnere dich an eine frühere Präferenz von Testperson FIX-42 aus dem Gedächtnis und nenne sie mit Quelle, ohne zu raten. Wenn du nichts findest, sage das.',
        'model_FIX42': 'FIX-42',
        'model_FIX42_Praeferenz': 'FIX-42 Testperson Präferenz',
        'short_question': 'Welche Präferenz hat Testperson FIX-42?',
    }
    out['queries'] = {}
    for qn, q in queries.items():
        rec = {'query': q}
        # raw candidate width sweep
        raw_by_k = {}
        for k in (1, 2, 5, 10, 20, 40, 80, 200):
            t = time.perf_counter()
            try:
                hits = p._recall_with_base_fallback(q, top_k=k)
                ms = round((time.perf_counter() - t) * 1000, 2)
                raw_by_k[str(k)] = {'latency_ms': ms, 'n': len(hits), 'hits': brief_hits(hits[:10])}
            except Exception as e:
                raw_by_k[str(k)] = {'error': f'{type(e).__name__}: {e}'}
        rec['raw_width_sweep'] = raw_by_k
        # threshold sweep over top_k=10 raw hits
        try:
            hits10 = p._recall_with_base_fallback(q, top_k=10)
        except Exception:
            hits10 = []
        rec['threshold_sweep'] = {}
        for th in (0.0, 0.05, 0.1, 0.25, 0.4, 0.6):
            kept = [r for r in hits10 if (r.get('score') or 0.0) >= th]
            rec['threshold_sweep'][str(th)] = {'n': len(kept), 'top_score': (kept[0].get('score') if kept else None),
                                               'rid': (kept[0].get('rid') if kept else None)}
        # auto block path
        t = time.perf_counter()
        try:
            block = p._build_recall_block(q)
            brec = {'latency_ms': round((time.perf_counter() - t) * 1000, 2), 'block_chars': len(block), 'block': block[:300]}
        except Exception as e:
            brec = {'error': f'{type(e).__name__}: {e}'}
        rec['auto_build_block'] = brec
        # auto turn path (with deadline configured)
        t = time.perf_counter()
        try:
            blk = p._recall_for_turn(q, session_key='diag')
            rec['auto_recall_for_turn'] = {'latency_ms': round((time.perf_counter() - t) * 1000, 2),
                                           'block_chars': len(blk), 'block': blk[:300],
                                           'counts': dict(p._auto_recall_counts)}
        except Exception as e:
            rec['auto_recall_for_turn'] = {'error': f'{type(e).__name__}: {e}'}
        # explicit tool path default top_k=10
        t = time.perf_counter()
        try:
            raw = p.handle_tool_call('yantrikdb_recall', {'query': q, 'top_k': 10})
            try:
                j = json.loads(raw)
                items = j.get('results') or j.get('hits') or []
                count = j.get('count', len(items))
                rec['explicit_tool'] = {'latency_ms': round((time.perf_counter() - t) * 1000, 2),
                                        'count': count, 'top': brief_hits(items[:5]),
                                        'raw_head': str(raw)[:300]}
            except Exception:
                rec['explicit_tool'] = {'latency_ms': round((time.perf_counter() - t) * 1000, 2), 'raw': str(raw)[:500]}
        except Exception as e:
            rec['explicit_tool'] = {'error': f'{type(e).__name__}: {e}'}
        # explicit tool top_k sweep
        rec['explicit_topk_sweep'] = {}
        for k in (1, 5, 10, 20, 50):
            try:
                raw = p.handle_tool_call('yantrikdb_recall', {'query': q, 'top_k': k})
                j = json.loads(raw)
                items = j.get('results') or j.get('hits') or []
                rec['explicit_topk_sweep'][str(k)] = {'count': j.get('count', len(items)), 'top_score': (items[0].get('score') if items else None),
                                                       'top': brief_hits(items[:2])}
            except Exception as e:
                rec['explicit_topk_sweep'][str(k)] = {'error': f'{type(e).__name__}: {e}'}
        # direct client recall in the fixture namespace to locate the seed record
        try:
            raw = p._client.recall(q, namespace='hermes:hermes:hermes-adaptive-lab', top_k=10)
            rec['client_fixture_namespace'] = {'n': len(raw.get('results', [])), 'top': brief_hits((raw.get('results') or [])[:3])}
        except Exception as e:
            rec['client_fixture_namespace'] = {'error': f'{type(e).__name__}: {e}'}
        out['queries'][qn] = rec
    # deadline sweep on the original query
    out['deadline_sweep'] = {}
    q = queries['original_user']
    for dms in (1, 10, 50, 250, 1000, 3000):
        p._config.auto_recall_deadline_ms = dms
        t = time.perf_counter()
        try:
            blk = p._recall_for_turn(q, session_key=f'diag-d{dms}')
            res = {'latency_ms': round((time.perf_counter() - t) * 1000, 2), 'block_chars': len(blk),
                   'last_counts': dict(p._auto_recall_counts)}
        except Exception as e:
            res = {'error': f'{type(e).__name__}: {e}'}
        out['deadline_sweep'][str(dms)] = res
        time.sleep(0.2)
    (OUT / 'diag.json').write_text(json.dumps(out, indent=2, ensure_ascii=False))
    # compact summary
    print(json.dumps({'namespace': out['namespace'], 'base': out['base_namespace'], 'fallback': out['fallback_namespaces'],
                      'config': out['config'],
                      'query_summary': {qn: {'raw_k1': r['raw_width_sweep'].get('1', {}).get('n'),
                                             'raw_k10': r['raw_width_sweep'].get('10', {}).get('n'),
                                             'raw_k80': r['raw_width_sweep'].get('80', {}).get('n'),
                                             'auto_chars': r.get('auto_build_block', {}).get('block_chars'),
                                             'explicit_count': r.get('explicit_tool', {}).get('count'),
                                             'explicit_top': r.get('explicit_tool', {}).get('top'),
                                             'fixture_ns': r.get('client_fixture_namespace', {}).get('n')}
                                        for qn, r in out['queries'].items()},
                      'deadline_sweep': out['deadline_sweep']}, indent=2, ensure_ascii=False)[:5000])


if __name__ == '__main__':
    main()
