#!/usr/bin/env python3
"""Isolated benchmark for the tool_search_catalog admission gate (baseline vs local fixes)."""
import json, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
sys.path.insert(0, str(LAB / 'scripts'))
import tools.tool_search_catalog as tcs
import capability_discovery_bench as cb

# ensure fake registry mapping for build_catalog
tcs._registry_toolset = lambda name: f"mcp-{name.split('__')[1]}" if len(name.split('__')) >= 3 else 'other'


def search_v1(catalog, query, limit=5, *, corpus_stats=None):
    query_tokens = tcs._tokenize(query) if catalog and limit > 0 else []
    if not query_tokens:
        return []
    stats = corpus_stats or tcs._corpus_stats(catalog)
    doc_freq = stats[2]
    answerable = [t for t in query_tokens if doc_freq.get(t, 0) > 0]
    if not answerable:
        return []
    gate = tcs._gate_token(answerable, doc_freq, stats[3])
    required_terms = tcs._required_term_coverage(len(set(answerable)))
    exact_name = query.strip().lower()
    def admitted(entry):
        if entry.name.lower() == exact_name:
            return True
        toks = set(entry._tokens)
        return gate in toks and sum(1 for t in set(answerable) if t in toks) >= required_terms
    scored = [(float('inf') if entry.name.lower() == exact_name else tcs._bm25_score(query_tokens, entry._tokens, *stats), entry)
              for entry in catalog if admitted(entry)]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in scored[:limit]]


def search_v2(catalog, query, limit=5, *, corpus_stats=None):
    """Answerable gate + OOV guard: require enough answerable evidence when query has OOV terms."""
    query_tokens = tcs._tokenize(query) if catalog and limit > 0 else []
    if not query_tokens:
        return []
    stats = corpus_stats or tcs._corpus_stats(catalog)
    doc_freq = stats[2]
    n_docs = stats[3]
    exact_name = query.strip().lower()
    if exact_name:
        for e in catalog:
            if e.name.lower() == exact_name:
                return [e]
    answerable = [t for t in query_tokens if doc_freq.get(t, 0) > 0]
    oov = [t for t in query_tokens if doc_freq.get(t, 0) == 0]
    if not answerable:
        return []
    if oov:
        ratio = len(answerable) / len(query_tokens)
        informative = [t for t in set(answerable) if doc_freq.get(t, 0) <= max(1, int(0.25 * n_docs))]
        # A mostly-answerable query may rely on one rare name (e.g., a service); a
        # query at the 50% boundary needs at least two discriminative answerable terms.
        if ratio < 0.5 or (ratio < 0.75 and len(informative) < 2):
            return []
    gate = tcs._gate_token(answerable, doc_freq, n_docs)
    required_terms = tcs._required_term_coverage(len(set(answerable)))
    def admitted(entry):
        toks = set(entry._tokens)
        return gate in toks and sum(1 for t in set(answerable) if t in toks) >= required_terms
    scored = [(float('inf') if entry.name.lower() == exact_name else tcs._bm25_score(query_tokens, entry._tokens, *stats), entry)
              for entry in catalog if admitted(entry)]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in scored[:limit]]


def search_v1_guard(catalog, query, limit=5, *, corpus_stats=None):
    # Earlier draft (rejected); kept for the benchmark record only.
    # Same as v1 but reject when the only answerable evidence is a very common token
    # (prevents a mixed OOV query with one stopword from returning arbitrary tools).
    query_tokens = tcs._tokenize(query) if catalog and limit > 0 else []
    if not query_tokens:
        return []
    stats = corpus_stats or tcs._corpus_stats(catalog)
    doc_freq = stats[2]
    n_docs = stats[3]
    answerable = [t for t in query_tokens if doc_freq.get(t, 0) > 0]
    if not answerable:
        return []
    gate = tcs._gate_token(answerable, doc_freq, n_docs)
    if doc_freq.get(gate, 0) >= max(1, int(0.5 * n_docs)):
        return []
    required_terms = tcs._required_term_coverage(len(set(answerable)))
    exact_name = query.strip().lower()
    def admitted(entry):
        if entry.name.lower() == exact_name:
            return True
        toks = set(entry._tokens)
        return gate in toks and sum(1 for t in set(answerable) if t in toks) >= required_terms
    scored = [(float('inf') if entry.name.lower() == exact_name else tcs._bm25_score(query_tokens, entry._tokens, *stats), entry)
              for entry in catalog if admitted(entry)]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in scored[:limit]]


def build_catalog(n=100):
    defs = [cb.make_tool_def(f"mcp__{s}__{a}", a, s, d) for s, a, d in cb.TARGET_TOOLS]
    i = 0
    while len(defs) < n:
        s = cb.TOOL_SERVICES[i % len(cb.TOOL_SERVICES)]
        a = cb.TOOL_ACTIONS[(i // len(cb.TOOL_SERVICES)) % len(cb.TOOL_ACTIONS)]
        o = cb.TOOL_OBJS[(i * 5) % len(cb.TOOL_OBJS)]
        name = f"mcp__{s}__{a}_{o}_{i}"
        if not any(x['function']['name'] == name for x in defs):
            defs.append(cb.make_tool_def(name, a, s, f"{a.capitalize()} a {o} in {s} with query, id, and payload filters."))
        i += 1
    return tcs.build_catalog(defs)


def eval_policy(fn, cat, stats, label):
    direct = 0; d5 = 0; para = 0; p5 = 0; p_mrr = 0.0
    for (s, a, d) in cb.TARGET_TOOLS:
        exp = f"mcp__{s}__{a}"
        qd = f"{a.replace('_', ' ')} {s} {d.split('.')[0]}"
        qp = cb.PARAPHRASE_TOOL_QUERIES[(s, a)]
        rd = [e.name for e in fn(cat, qd, 5, corpus_stats=stats)]
        rp = [e.name for e in fn(cat, qp, 5, corpus_stats=stats)]
        if rd and rd[0] == exp: direct += 1
        if exp in rd: d5 += 1
        if rp and rp[0] == exp: para += 1
        if exp in rp: p5 += 1; p_mrr += 1.0 / (rp.index(exp) + 1)
    neg = [q for q in cb.NEG_TOOL_QUERIES]
    neg_mixed = ["the quantum flux capacitor", "a teleport across galaxies", "list quantum chromodynamics", "get potato starch symphony", "create lavender on mars"]
    return {
        'policy': label, 'direct_hit1': direct / len(cb.TARGET_TOOLS), 'direct_hit5': d5 / len(cb.TARGET_TOOLS),
        'paraphrase_hit1': para / len(cb.TARGET_TOOLS), 'paraphrase_hit5': p5 / len(cb.TARGET_TOOLS),
        'paraphrase_mrr5': round(p_mrr / len(cb.TARGET_TOOLS), 4),
        'irrelevant_all_oov_nonempty': sum(1 for q in neg if fn(cat, q, 5, corpus_stats=stats)),
        'irrelevant_mixed_nonempty': sum(1 for q in neg_mixed if fn(cat, q, 5, corpus_stats=stats)),
    }


def main():
    out = {}
    for n in (100, 500):
        cat = build_catalog(n); stats = tcs._corpus_stats(cat)
        out[str(n)] = [eval_policy(tcs.search_catalog, cat, stats, 'baseline'),
                       eval_policy(search_v1, cat, stats, 'v1_answerable_gate'),
                       eval_policy(search_v1_guard, cat, stats, 'v1_guard_common_gate'),
                       eval_policy(search_v2, cat, stats, 'v2_answerable_ratio_informative')]
    # ambiguous descriptions: 6 services with identical description
    amb_defs = []
    for svc in ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta']:
        amb_defs.append(cb.make_tool_def(f"mcp__{svc}__search_issues", 'search_issues', svc,
                                         'Search issues in a repository by query, label, or author.'))
    amb_cat = tcs.build_catalog(amb_defs); amb_stats = tcs._corpus_stats(amb_cat)
    probes = [
        ('find open bugs in a repository by label and author', 'mcp__alpha__search_issues'),
        ('search issues in beta by label', 'mcp__beta__search_issues'),
        ('author query for gamma repository issues', 'mcp__gamma__search_issues'),
    ]
    amb = {'baseline': 0, 'v1_answerable_gate': 0, 'v1_guard_common_gate': 0, 'v2_answerable_ratio_informative': 0}
    for q, exp in probes:
        # ambiguous: any of the six issue-search tools is a valid answer; count top5 nonempty/contains service?
        for label, fn in [('baseline', tcs.search_catalog), ('v1_answerable_gate', search_v1),
                          ('v1_guard_common_gate', search_v1_guard), ('v2_answerable_ratio_informative', search_v2)]:
            res = [e.name for e in fn(amb_cat, q, 5, corpus_stats=amb_stats)]
            if exp in res: amb[label] += 1
    out['ambiguous'] = {'probes': len(probes), 'top5_contains_expected': amb,
                        'note': 'identical descriptions across 6 services; only service name distinguishes'}
    p = LAB / 'results/capability-discovery/tool-gate-fix-bench.json'
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
