#!/usr/bin/env python3
"""Offline hit-quality benchmark for large synthetic skill and tool catalogs.

Uses the real BM25 implementations from the lab:
- skill retrieval: profile-home/plugins/skill-retrieval/scripts/bm25_retriever.py (BM25Index)
- tool discovery: hermes-agent/tools/tool_search_catalog.py (build_catalog + search_catalog)
No model calls. Labels are constructed with the test set (development set), so numbers are
an upper-bound construction check, not a holdout claim.
"""
import importlib.util, json, math, os, random, sys, time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
OUT = LAB / 'results' / 'capability-discovery'
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261216

TARGET_SKILLS = [
    ("invoice-reconciliation", "Abgleicht Rechnungen mit Bankzahlungen und markiert offene Posten.", "Rechnungen mit Bankzahlungen abgleichen und offene Posten finden"),
    ("calendar-merge", "Führt mehrere Kalender zusammen und findet Terminkonflikte.", "mehrere Kalender zusammenführen und Terminkonflikte erkennen"),
    ("contract-review", "Prüft Verträge auf Risikoklauseln und fehlende Pflichtangaben.", "Vertrag auf Risikoklauseln prüfen"),
    ("vendor-onboarding", "Legt Lieferanten mit Steuerdaten und Bankverbindung an.", "neuen Lieferanten mit Steuerdaten anlegen"),
    ("expense-audit", "Prüft Spesenabrechnungen gegen Richtlinien und Belege.", "Spesenabrechnung gegen Belege und Richtlinien prüfen"),
    ("payroll-export", "Exportiert Lohnabrechnungen für die Buchhaltung.", "Lohnabrechnungen für Buchhaltung exportieren"),
    ("inventory-forecast", "Prognostiziert Lagerbestände aus Absatzdaten.", "Lagerbestand aus Verkaufszahlen prognostizieren"),
    ("shipment-tracking", "Verfolgt Sendungen und meldet Verzögerungen.", "Sendung verfolgen und Verspätungen melden"),
    ("supplier-scorecard", "Bewertet Lieferanten nach Qualität und Lieferzeit.", "Lieferanten nach Qualität und Lieferzeit bewerten"),
    ("ticket-triage", "Sortiert Support-Tickets nach Dringlichkeit und Team.", "Support-Tickets nach Dringlichkeit und Team sortieren"),
    ("refund-processing", "Bearbeitet Rückerstattungen und prüft Zahlungslimits.", "Rückerstattung bearbeiten und Zahlungslimit prüfen"),
    ("customer-dedupe", "Findet doppelte Kunden- und Kontaktdatensätze.", "doppelte Kunden- und Kontaktdatensätze finden"),
    ("document-index", "Indexiert Dokumente und vergibt Metadaten-Tags.", "Dokumente indexieren und Metadaten-Tags vergeben"),
    ("meeting-notes", "Extrahiert Entscheidungen und Aufgaben aus Besprechungsnotizen.", "Entscheidungen und Aufgaben aus Besprechungsnotizen extrahieren"),
    ("policy-search", "Durchsucht Richtlinien und nennt die passende Fundstelle.", "Richtlinien durchsuchen und Fundstelle nennen"),
    ("survey-analysis", "Wertet Umfrageantworten aus und erzeugt Kreuztabellen.", "Umfrageantworten auswerten und Kreuztabellen erzeugen"),
    ("forecast-model", "Trainiert ein Zeitreihenmodell für Absatzprognosen.", "Zeitreihenmodell für Absatzprognose trainieren"),
    ("anomaly-alert", "Erkennt Ausreißer in Sensordaten und löst Alarme aus.", "Ausreißer in Sensordaten erkennen und Alarm auslösen"),
    ("backup-verify", "Prüft Backups auf Integrität und Wiederherstellbarkeit.", "Backup auf Integrität und Wiederherstellbarkeit prüfen"),
    ("secret-scan", "Sucht versehentlich eingecheckte Geheimnisse im Repository.", "versehentlich eingecheckte Geheimnisse im Repository suchen"),
    ("release-notes", "Erzeugt Release-Hinweise aus Commits und Issues.", "Release-Hinweise aus Commits und Issues erzeugen"),
    ("dependency-graph", "Visualisiert Abhängigkeiten zwischen Modulen und Paketen.", "Abhängigkeiten zwischen Modulen und Paketen visualisieren"),
    ("api-mock", "Erzeugt Mock-Server aus einer OpenAPI-Spezifikation.", "Mock-Server aus OpenAPI-Spezifikation erzeugen"),
    ("log-search", "Durchsucht Anwendungsprotokolle nach Fehlern und Korrelationen.", "Anwendungsprotokolle nach Fehlern durchsuchen"),
    ("travel-booking", "Bucht Flüge und Hotels nach Reiserichtlinie.", "Flug und Hotel nach Reiserichtlinie buchen"),
    ("room-booking", "Findet freie Besprechungsräume und reserviert sie.", "freien Besprechungsraum finden und reservieren"),
    ("employee-offboarding", "Deaktiviert Konten und sammelt Geräte bei Austritt ein.", "Konten bei Austritt deaktivieren und Geräte sammeln"),
    ("training-plan", "Erstellt einen Lernplan aus Kompetenzlücken.", "Lernplan aus Kompetenzlücken erstellen"),
    ("safety-inspection", "Prüft Arbeitsplätze gegen Sicherheitschecklisten.", "Arbeitsplatz gegen Sicherheitscheckliste prüfen"),
    ("weather-alert", "Warnt vor Unwetter für Standorte und Lieferketten.", "vor Unwetter an Standorten warnen"),
]
NEG_SKILL_QUERIES = [
    "quantum chromodynamics lattice renormalization",
    "zwischenmenschliche Sternenparallaxe im Nebel",
    "xylophone marmalade subterranean",
    "phantastische Ozeanographie ohne Kontext",
    "translate ancient cuneiform tablets into Klingon",
]
PARAPHRASE_SKILL_QUERIES = {
    "invoice-reconciliation": "offene Forderungen mit Kontoauszügen abstimmen",
    "calendar-merge": "Termine aus mehreren Quellen zusammenlegen und Überschneidungen melden",
    "contract-review": "Risiko in Vereinbarungen erkennen und fehlende Angaben melden",
    "vendor-onboarding": "neue Geschäftspartner mit Steuer- und Kontodaten erfassen",
    "expense-audit": "Spesen gegen Richtlinien und Belege kontrollieren",
    "payroll-export": "Gehaltsdaten für die Buchhaltung bereitstellen",
    "inventory-forecast": "Bestand aus Verkaufszahlen vorhersagen",
    "shipment-tracking": "Pakete verfolgen und Verspätungen melden",
    "supplier-scorecard": "Zulieferer nach Qualität und Lieferzeit bewerten",
    "ticket-triage": "Anfragen nach Dringlichkeit und Team sortieren",
    "refund-processing": "Rückzahlungen bearbeiten und Limits prüfen",
    "customer-dedupe": "doppelte Kontakte und Kundendatensätze finden",
    "document-index": "Dateien mit Metadaten-Tags versehen und indexieren",
    "meeting-notes": "Entscheidungen und To-dos aus Protokollen ziehen",
    "policy-search": "interne Regeln durchsuchen und Fundstelle nennen",
    "survey-analysis": "Umfrageantworten auswerten und Kreuztabellen erzeugen",
    "forecast-model": "Prognosemodell für Absatzzeitreihen trainieren",
    "anomaly-alert": "Ausreißer in Messwerten erkennen und Alarm auslösen",
    "backup-verify": "Sicherungen auf Integrität und Wiederherstellbarkeit testen",
    "secret-scan": "versehentlich gespeicherte Zugangsdaten im Repository aufspüren",
    "release-notes": "Änderungshinweise aus Commits und Issues erzeugen",
    "dependency-graph": "Abhängigkeiten zwischen Modulen und Paketen visualisieren",
    "api-mock": "Mock-Server aus OpenAPI-Spezifikation erzeugen",
    "log-search": "Anwendungsprotokolle nach Fehlern durchsuchen",
    "travel-booking": "Flug und Hotel nach Reiserichtlinie buchen",
    "room-booking": "freien Besprechungsraum finden und reservieren",
    "employee-offboarding": "Konten bei Austritt deaktivieren und Geräte sammeln",
    "training-plan": "Lernplan aus Kompetenzlücken erstellen",
    "safety-inspection": "Arbeitsplatz gegen Sicherheitschecklisten prüfen",
    "weather-alert": "vor Unwetter an Standorten warnen",
}

SKILL_DOMAINS = ["finance", "hr", "inventory", "support", "legal", "ops", "security", "travel", "research", "sales", "manufacturing", "health"]
SKILL_VERBS = ["prüft", "erstellt", "exportiert", "importiert", "analysiert", "synchronisiert", "überwacht", "korrigiert", "archiviert", "berechnet", "validiert", "verteilt"]
SKILL_OBJS = ["Berichte", "Datensätze", "Tabellen", "Anträge", "Verträge", "Ereignisse", "Aufgaben", "Dateien", "Meldungen", "Kennzahlen", "Listen", "Belege"]
SKILL_TARGETS = ["Finanzen", "Personal", "Lager", "Kunden", "Verträge", "Betrieb", "Sicherheit", "Reisen", "Forschung", "Vertrieb", "Produktion", "Gesundheit"]

TARGET_TOOLS = [
    ("github", "search_issues", "Search GitHub issues and pull requests by query, label, or author in a repository."),
    ("github", "create_pull_request", "Create a pull request from a branch with title, body, and reviewers."),
    ("gmail", "send_message", "Send an email message with recipients, subject, body, and attachments."),
    ("gmail", "search_threads", "Search email threads by sender, subject, label, or full-text query."),
    ("calendar", "create_event", "Create a calendar event with attendees, start time, end time, and location."),
    ("calendar", "find_free_slots", "Find free meeting slots across calendars for a list of attendees."),
    ("jira", "transition_issue", "Transition a Jira issue to a new workflow status with a comment."),
    ("jira", "search_issues", "Search Jira issues using JQL query and project filters."),
    ("slack", "post_message", "Post a message to a Slack channel or thread with mentions."),
    ("slack", "search_messages", "Search Slack messages in channels and threads by keyword."),
    ("notion", "create_page", "Create a Notion page inside a database with properties and markdown content."),
    ("notion", "query_database", "Query a Notion database with filters and sorts."),
    ("drive", "upload_file", "Upload a file to Google Drive folder with metadata and sharing settings."),
    ("drive", "list_files", "List Drive files in a folder filtered by name and mime type."),
    ("linear", "create_issue", "Create a Linear issue with title, description, team, priority, and assignee."),
    ("linear", "update_issue", "Update a Linear issue state, priority, assignee, or labels."),
    ("stripe", "create_refund", "Create a refund for a Stripe payment intent with amount and reason."),
    ("stripe", "list_invoices", "List Stripe invoices filtered by customer, status, and date range."),
    ("shopify", "update_inventory", "Update Shopify inventory levels for a product variant at a location."),
    ("shopify", "list_orders", "List Shopify orders filtered by status, customer, and date."),
]
NEG_TOOL_QUERIES = [
    "teleport quantum flux capacitor across galaxies",
    "translate hieroglyphics into klingon",
    "synthesize piano concerto from potato starch",
    "calibrate hyperspace drive matrix",
    "grow lavender on mars",
]
PARAPHRASE_TOOL_QUERIES = {
    ("github", "search_issues"): "find open bugs in a repository by label and author",
    ("github", "create_pull_request"): "open a pull request from my branch for review",
    ("gmail", "send_message"): "email someone a report with an attachment",
    ("gmail", "search_threads"): "look through my inbox for messages from a sender",
    ("calendar", "create_event"): "schedule a meeting with attendees and a location",
    ("calendar", "find_free_slots"): "find when everyone on the team is free for a meeting",
    ("jira", "transition_issue"): "move a Jira ticket to done with a comment",
    ("jira", "search_issues"): "run a JQL query to find project tickets",
    ("slack", "post_message"): "send a message to a Slack channel or thread",
    ("slack", "search_messages"): "find what people said in Slack by keyword",
    ("notion", "create_page"): "add a new page to a Notion database with properties",
    ("notion", "query_database"): "filter and sort rows in a Notion database",
    ("drive", "upload_file"): "store a document in a shared Google Drive folder",
    ("drive", "list_files"): "see files in a Drive folder by name or type",
    ("linear", "create_issue"): "file a bug with priority and assignee in Linear",
    ("linear", "update_issue"): "change the state or owner of a Linear issue",
    ("stripe", "create_refund"): "give a customer their money back for a card payment",
    ("stripe", "list_invoices"): "find unpaid invoices for a customer in Stripe",
    ("shopify", "update_inventory"): "adjust stock counts for a product at a warehouse",
    ("shopify", "list_orders"): "show recent orders from a store by status and date",
}
TOOL_SERVICES = ["github", "gmail", "calendar", "jira", "slack", "notion", "drive", "linear", "stripe", "shopify", "zendesk", "hubspot", "asana", "dropbox", "gitlab", "twilio", "datadog", "pagerduty", "salesforce", "airtable"]
TOOL_ACTIONS = ["list", "get", "create", "update", "delete", "search", "export", "import", "sync", "archive", "comment", "attach", "invite", "schedule", "cancel", "refund", "label", "close", "reopen", "assign", "validate", "render", "publish", "download", "upload"]
TOOL_OBJS = ["record", "item", "document", "event", "message", "report", "ticket", "account", "file", "entry", "task", "invoice", "contact", "project", "dataset", "comment"]


def load_bm25():
    path = LAB / 'profile-home/plugins/skill-retrieval/scripts/bm25_retriever.py'
    spec = importlib.util.spec_from_file_location('lab_bm25_retriever', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_tool_catalog():
    sys.path.insert(0, str(LAB / 'hermes-agent'))
    import tools.tool_search_catalog as tcs
    return tcs


def make_skill_catalog(n, rng):
    rows = [(f"target-{i}", f"{name.replace('-', ' ')}: {desc}") for i, (name, desc, _q) in enumerate(TARGET_SKILLS)]
    seen_names = {name for name, _, _ in TARGET_SKILLS}
    i = 0
    while len(rows) < n:
        dom = SKILL_DOMAINS[i % len(SKILL_DOMAINS)]
        verb = SKILL_VERBS[(i // len(SKILL_DOMAINS)) % len(SKILL_VERBS)]
        obj = SKILL_OBJS[(i // (len(SKILL_DOMAINS) * len(SKILL_VERBS))) % len(SKILL_OBJS)]
        target = SKILL_TARGETS[(i * 7) % len(SKILL_TARGETS)]
        name = f"{dom}-{verb}-{obj}-{i}".lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
        if name not in seen_names:
            seen_names.add(name)
            desc = f"{verb} {obj} für {target} mit Statusbericht und Abgleich. {verb} {obj} automatisch im Bereich {dom}."
            rows.append((name, f"{name.replace('-', ' ')}: {desc}"))
        i += 1
    rng.shuffle(rows)
    return rows


def metrics_for(order, expected):
    ranks = {e: (i + 1) for i, e in enumerate(order)}
    out = {'hit@1': 0.0, 'hit@5': 0.0, 'hit@6': 0.0, 'mrr': 0.0}
    for e in expected:
        r = ranks.get(e)
        if r:
            if r == 1: out['hit@1'] += 1
            if r <= 5: out['hit@5'] += 1
            if r <= 6: out['hit@6'] += 1
            out['mrr'] += 1.0 / r
    k = max(len(expected), 1)
    return {kk: round(v / k, 4) for kk, v in out.items()}


def _skill_metrics(idx, qlist, ids):
    agg = {'hit@1': 0.0, 'hit@5': 0.0, 'hit@6': 0.0, 'mrr': 0.0}
    margins = []
    for i, q in enumerate(qlist):
        tid = f"target-{i}"
        res = idx.retrieve(q, top_k=10)
        gold = next((s for rid, s in res if rid == tid), None)
        best_non = max((s for rid, s in res if rid != tid), default=0.0)
        rank = next((r + 1 for r, (rid, _s) in enumerate(res) if rid == tid), None)
        if rank:
            if rank == 1: agg['hit@1'] += 1
            if rank <= 5: agg['hit@5'] += 1
            if rank <= 6: agg['hit@6'] += 1
            agg['mrr'] += 1.0 / rank
        margins.append(round((gold or 0.0) - best_non, 4))
    k = max(len(qlist), 1)
    return {kk: round(v / k, 4) for kk, v in agg.items()}, round(sum(margins) / k, 4)


def bench_skills():
    bm = load_bm25()
    results = []
    for n in (100, 300, 600, 1000):
        catalog = make_skill_catalog(n, random.Random(SEED + n))
        ids = [r[0] for r in catalog]
        texts = [r[1] for r in catalog]
        idx = bm.BM25Index()
        t0 = time.time()
        idx.build(ids, texts)
        build_ms = (time.time() - t0) * 1000
        direct_q = [q for (_name, _desc, q) in TARGET_SKILLS]
        para_q = [PARAPHRASE_SKILL_QUERIES[name] for (name, _desc, _q) in TARGET_SKILLS]
        m_direct, margin_direct = _skill_metrics(idx, direct_q, ids)
        m_para, margin_para = _skill_metrics(idx, para_q, ids)
        neg_scores = []
        for q in NEG_SKILL_QUERIES:
            res = idx.retrieve(q, top_k=6)
            neg_scores.append({'query': q, 'top_score': round(res[0][1], 4) if res else 0.0, 'hits': len(res)})
        results.append({'n_skills': n, 'build_ms': round(build_ms, 2),
                        'metrics_direct': m_direct, 'metrics_paraphrase': m_para,
                        'mean_margin_direct': margin_direct, 'mean_margin_paraphrase': margin_para,
                        'queries': len(TARGET_SKILLS), 'negative_queries': len(NEG_SKILL_QUERIES),
                        'negative_nonempty': sum(1 for x in neg_scores if x['hits'] > 0),
                        'negative_top_scores': [x['top_score'] for x in neg_scores]})
        print('SKILLS', n, 'direct', m_direct, 'paraphrase', m_para, 'build_ms', results[-1]['build_ms'], 'neg_nonempty', results[-1]['negative_nonempty'])
    return results


def make_tool_def(name, action, service, desc):
    return {'type': 'function', 'function': {
        'name': name,
        'description': desc,
        'parameters': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'query': {'type': 'string'}, 'payload': {'type': 'object'}}},
    }}


def bench_tools():
    tcs = load_tool_catalog()
    # avoid registry lookup side effects: treat all as mcp-<service>
    def fake_toolset(name):
        parts = name.split('__')
        return f"mcp-{parts[1]}" if len(parts) >= 3 else "other"
    tcs._registry_toolset = fake_toolset
    results = []
    for n in (100, 300, 500):
        rng = random.Random(SEED + 1000 + n)
        defs = []
        seen = set()
        # target tools first
        for service, action, desc in TARGET_TOOLS:
            name = f"mcp__{service}__{action}"
            if name in seen: continue
            seen.add(name)
            defs.append(make_tool_def(name, action, service, desc))
        i = 0
        while len(defs) < n:
            service = TOOL_SERVICES[i % len(TOOL_SERVICES)]
            action = TOOL_ACTIONS[(i // len(TOOL_SERVICES)) % len(TOOL_ACTIONS)]
            obj = TOOL_OBJS[(i * 5) % len(TOOL_OBJS)]
            name = f"mcp__{service}__{action}_{obj}_{i}"
            if name in seen:
                i += 1; continue
            seen.add(name)
            desc = f"{action.capitalize()} a {obj} in {service} with query, id, and payload filters."
            defs.append(make_tool_def(name, action, service, desc))
            i += 1
        rng.shuffle(defs)
        cat = tcs.build_catalog(defs)
        stats = tcs._corpus_stats(cat)

        def _tool_metrics(queries):
            agg = {'hit@1': 0.0, 'hit@5': 0.0, 'mrr': 0.0}
            rows = []
            for (service, action, desc), q in zip(TARGET_TOOLS, queries):
                expected = f"mcp__{service}__{action}"
                res = tcs.search_catalog(cat, q, limit=5, corpus_stats=stats)
                got = [e.name for e in res]
                rank = got.index(expected) + 1 if expected in got else None
                if rank:
                    if rank == 1: agg['hit@1'] += 1
                    if rank <= 5: agg['hit@5'] += 1
                    agg['mrr'] += 1.0 / rank
                rows.append({'query': q, 'expected': expected, 'got': got, 'rank': rank})
            k = max(len(rows), 1)
            return {kk: round(v / k, 4) for kk, v in agg.items()}, rows

        direct_q = [f"{action.replace('_', ' ')} {service} {desc.split('.')[0]}" for service, action, desc in TARGET_TOOLS]
        para_q = [PARAPHRASE_TOOL_QUERIES[(service, action)] for service, action, _desc in TARGET_TOOLS]
        m_direct, rows_direct = _tool_metrics(direct_q)
        m_para, rows_para = _tool_metrics(para_q)
        neg = []
        for q in NEG_TOOL_QUERIES:
            res = tcs.search_catalog(cat, q, limit=5, corpus_stats=stats)
            neg.append({'query': q, 'hits': [e.name for e in res]})
        results.append({'n_tools': n, 'metrics_direct': m_direct, 'metrics_paraphrase': m_para,
                        'catalog_size': len(cat),
                        'negative_nonempty': sum(1 for x in neg if x['hits']),
                        'negative_query_count': len(neg),
                        'example_misses_paraphrase': [r for r in rows_para if r['rank'] is None][:3]})
        print('TOOLS', n, 'direct', m_direct, 'paraphrase', m_para, 'neg_nonempty', results[-1]['negative_nonempty'])
    return results


def main():
    out = {'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'seed': SEED,
           'note': 'development-set construction; labels/targets are authored with the queries; not a holdout',
           'skills': bench_skills(), 'tools': bench_tools()}
    p = OUT / 'discovery-bench.json'
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    os.chmod(p, 0o600)
    print('WROTE', p)
    print(json.dumps(out['skills'], indent=1)[:2500])
    print(json.dumps(out['tools'], indent=1)[:2500])


if __name__ == '__main__':
    main()
