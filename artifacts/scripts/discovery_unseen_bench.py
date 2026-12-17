#!/usr/bin/env python3
"""Unseen-query check of the local tool-search gate fix, kept separate from Phase 3."""
import importlib.util, json, sys, time
from pathlib import Path
LAB = Path('<AOA_LAB_ROOT>')
sys.path.insert(0, str(LAB / 'hermes-agent'))
sys.path.insert(0, str(LAB / 'scripts'))
import capability_discovery_bench as cb

UNSEEN_TOOLS = [
    ('github', 'search_issues', 'look up reported bugs in a repo filtered by labels'),
    ('github', 'create_pull_request', 'submit a branch as a pull request for review'),
    ('gmail', 'send_message', 'send an email with a file attached'),
    ('gmail', 'search_threads', 'find mails from a particular sender'),
    ('calendar', 'create_event', 'add a meeting to the calendar with guests'),
    ('calendar', 'find_free_slots', 'work out a time slot when all participants are available'),
    ('jira', 'transition_issue', 'mark a Jira ticket resolved and add a note'),
    ('jira', 'search_issues', 'find Jira tickets matching a JQL statement'),
    ('slack', 'post_message', 'write a note into a Slack channel'),
    ('slack', 'search_messages', 'search Slack history for a keyword'),
    ('notion', 'create_page', 'create a Notion record with fields'),
    ('notion', 'query_database', 'retrieve rows from a Notion collection'),
    ('drive', 'upload_file', 'put a file into a Google Drive directory'),
    ('drive', 'list_files', 'enumerate files stored in Google Drive'),
    ('linear', 'create_issue', 'open a new Linear bug with priority'),
    ('linear', 'update_issue', 'modify a Linear ticket owner or status'),
    ('stripe', 'create_refund', 'refund a card charge to a customer'),
    ('stripe', 'list_invoices', 'show Stripe bills for a client'),
    ('shopify', 'update_inventory', 'set stock for a Shopify variant'),
    ('shopify', 'list_orders', 'get Shopify purchases in a date range'),
]
UNSEEN_NEGATIVE = [
    'book a flight to Mars', 'create a sandwich recipe', 'play the piano in space',
    'send a telegram to Napoleon', 'write a poem about bananas', 'book a ticket to Mars with my credit card',
]
UNSEEN_AMBIGUOUS = [
    ('find reported bugs in alpha by label', 'mcp__alpha__search_issues'),
    ('search beta issues using an author filter', 'mcp__beta__search_issues'),
    ('look up gamma repository tickets by keyword', 'mcp__gamma__search_issues'),
]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def build_catalog(mod, n=200):
    defs = [cb.make_tool_def(f"mcp__{s}__{a}", a, s, d) for s, a, d in cb.TARGET_TOOLS]
    i = 0
    while len(defs) < n:
        s = cb.TOOL_SERVICES[i % len(cb.TOOL_SERVICES)]
        a = cb.TOOL_ACTIONS[(i // len(cb.TOOL_SERVICES)) % len(cb.TOOL_ACTIONS)]
        o = cb.TOOL_OBJS[(i * 5) % len(cb.TOOL_OBJS)]
        nm = f"mcp__{s}__{a}_{o}_{i}"
        if not any(x['function']['name'] == nm for x in defs):
            defs.append(cb.make_tool_def(nm, a, s, f"{a.capitalize()} a {o} in {s} with query, id, and payload filters."))
        i += 1
    mod._registry_toolset = lambda name: (f"mcp-{name.split('__')[1]}" if len(name.split('__')) >= 3 else 'other')
    return mod.build_catalog(defs)


def eval_mod(mod, label):
    cat = build_catalog(mod, 200); stats = mod._corpus_stats(cat)
    h1 = h5 = 0; mrr = 0.0
    for s, a, q in UNSEEN_TOOLS:
        exp = f"mcp__{s}__{a}"
        res = [e.name for e in mod.search_catalog(cat, q, limit=5, corpus_stats=stats)]
        if res and res[0] == exp: h1 += 1
        if exp in res: h5 += 1; mrr += 1.0 / (res.index(exp) + 1)
    neg = [q for q in UNSEEN_NEGATIVE if mod.search_catalog(cat, q, limit=5, corpus_stats=stats)]
    return {'policy': label, 'unseen_n': len(UNSEEN_TOOLS), 'hit@1': round(h1/len(UNSEEN_TOOLS), 4),
            'hit@5': round(h5/len(UNSEEN_TOOLS), 4), 'mrr5': round(mrr/len(UNSEEN_TOOLS), 4),
            'negative_nonempty': len(neg), 'negative_examples': neg}


def eval_ambiguous(orig, patched):
    defs = [cb.make_tool_def(f"mcp__{svc}__search_issues", 'search_issues', svc,
                             'Search issues in a repository by query, label, or author.')
            for svc in ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta']]
    out = {}
    for label, mod in [('baseline', orig), ('patched', patched)]:
        mod._registry_toolset = lambda name: (f"mcp-{name.split('__')[1]}" if len(name.split('__')) >= 3 else 'other')
        cat = mod.build_catalog(defs); stats = mod._corpus_stats(cat)
        ok = 0
        for q, exp in UNSEEN_AMBIGUOUS:
            res = [e.name for e in mod.search_catalog(cat, q, limit=5, corpus_stats=stats)]
            if exp in res: ok += 1
        out[label] = {'probes': len(UNSEEN_AMBIGUOUS), 'top5_contains_expected': ok}
    return out


def main():
    orig = load_module('ts_orig_unseen', LAB / 'variants/tool_search_catalog.original.py')
    patched = load_module('ts_patch_unseen', LAB / 'hermes-agent/tools/tool_search_catalog.py')
    out = {'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
           'label_note': 'all queries in this file are new and were not used to tune the gate',
           'tools': [eval_mod(orig, 'baseline_original'), eval_mod(patched, 'patched_local')],
           'ambiguous': eval_ambiguous(orig, patched)}
    p = LAB / 'results/capability-discovery/discovery-unseen.json'
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
