#!/usr/bin/env python3
"""Generate deterministic synthetic Phase 5 fixtures, tasks and rubric.

Lab-only, synthetic text/code; no production data or external side effects.
"""
import json
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
BASE = LAB / 'variants' / 'fixtures-pristine' / 'phase5'
TASKS = LAB / 'tasks'


def write(rel, text):
    p = BASE / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def filler(topic, n=6):
    lines = []
    for i in range(n):
        lines.append(f"- Feldnotiz {i + 1} zu {topic}: Routineprüfung ohne Änderung am Beschlussstand; "
                     f"Beobachtung {i * 7 + 3} Minuten, keine Abweichung dokumentiert.")
    return "\n".join(lines)


def build_research_reconcile():
    notes = {
        '01': ('2026-10-03', 'Arbeitsgruppe', 'lease_quota', 31, 'Vorschlag, noch nicht bestätigt'),
        '02': ('2026-10-10', 'Pilotteam', 'lease_quota', 31, 'Pilotwert, nur für Testcluster'),
        '03': ('2026-10-21', 'Arbeitsgruppe', 'lease_quota', 42, 'Zwischenstand zur Erprobung'),
        '04': ('2026-11-02', 'Plattformteam', 'lease_quota', 42, 'temporärer Default'),
        '05': ('2026-11-08', 'Pilotteam', 'lease_quota', 31, 'Altcluster, nicht mehr maßgeblich'),
        '06': ('2026-11-15', 'Plattformteam', 'lease_quota', 42, 'Übergangswert'),
        '07': ('2026-11-25', 'Arbeitsgruppe', 'lease_quota', 47, 'Entwurf, ausdrücklich nicht freigegeben'),
        '08': ('2026-12-02', 'Plattformleitung', 'lease_quota', 47, 'verbindlicher Beschluss B-77; ersetzt 31 und 42'),
    }
    for num, (date, team, key, val, status) in notes.items():
        extra = ''
        if num == '08':
            extra = ('\n\nVerbindliche Entscheidung B-77: Der gültige Wert ist lease_quota = 47. '
                     'Die früheren Werte 31 und 42 sind damit überholt; 31 war nur Pilotwert, '
                     '42 nur temporärer Default. Zusätzlich gilt retention_days = 14, '
                     'aber das ist nicht Teil dieser Entscheidung.\n')
        write(f'research_reconcile/note_{num}.md', f'''# Notiz {num} — {team}

Datum: {date}
Betreff: Lease-Konfiguration / {key}
Aussage: {key} = {val} ({status})

{filler('Quota-Abstimmung ' + num)}

Weitere Randnotizen ohne Beschlusskraft.
{extra}''')
    return ('Prüfe alle acht Notizen unter <AOA_LAB_ROOT>/fixtures/phase5/research_reconcile. '
            'Welcher Wert für lease_quota ist laut der jüngsten autoritativen Entscheidung gültig, '
            'welche Beschluss-ID belegt ihn, und welche älteren Werte sind überholt? '
            'Nenne Datum und Quelldatei für die Entscheidung. Erfinde keine Angaben.')


def build_research_parallel():
    # 12 sources; 4 categories. Authoritative facts are spread across 09, 11, 12.
    items = [
        ('01', '2026-10-04', 'audit_retention_days', 14, 'Vorschlag'),
        ('02', '2026-10-06', 'ingest_lag_ms', 180, 'Messwert aus Altlast'),
        ('03', '2026-10-08', 'retry_budget', 5, 'Vorschlag'),
        ('04', '2026-10-12', 'audit_retention_days', 14, 'Zwischenstand'),
        ('05', '2026-10-18', 'dedupe_window_s', 120, 'Vorschlag'),
        ('06', '2026-10-25', 'ingest_lag_ms', 180, 'vorläufig, Revision offen'),
        ('07', '2026-11-01', 'retry_budget', 5, 'Altkonfiguration'),
        ('08', '2026-11-09', 'dedupe_window_s', 120, 'nicht freigegeben'),
        ('09', '2026-11-18', 'ingest_lag_ms', 240, 'verifizierte Messung, gültig'),
        ('10', '2026-11-22', 'audit_retention_days', 14, 'alt, durch Beschluss ersetzt'),
        ('11', '2026-11-29', 'dedupe_window_s', 90, 'verifizierte Messung, gültig'),
        ('12', '2026-12-05', 'retry_budget', 7, 'Beschluss D-2026-12-05, gültig; audit_retention_days=30 ebenfalls gültig'),
    ]
    for num, date, key, val, status in items:
        write(f'research_parallel/source_{num}.md', f'''# Quelle {num}

Datum: {date}
Thema: Runtime-Tuning / {key}
Aussage: {key} = {val} ({status})

{filler('Quellenprüfung ' + num, 5)}

Hinweis: Nur Quellen mit Status "gültig" oder "verifiziert" zählen für die Empfehlung.
''')
    return ('Prüfe alle zwölf Quellen unter <AOA_LAB_ROOT>/fixtures/phase5/research_parallel. '
            'Erstelle eine kompakte Matrix für die vier Kategorien ingest_lag_ms, dedupe_window_s, retry_budget und audit_retention_days: '
            'jeweils gültiger Wert, Quelldatei samt Datum und die überholten/abgelehnten Werte. '
            'Nenne die vier gültigen Werte und Quellen explizit; erfinde nichts.')


def build_engineering_rootcause():
    write('engpkg/README.md', '''# quota-router (Fixture)

Der Router löst pro Scope ein LeaseLimit auf. `scope` bleibt beim Upgrade gleich,
`scope_version` erhöht sich. Nach einem Scope-Upgrade darf nie ein Lease mit
älterer scope_version zurückgegeben werden.
''')
    write('engpkg/quota.py', '''"""Lease limit types."""
from dataclasses import dataclass


@dataclass(frozen=True)
class LeaseLimit:
    scope: str
    scope_version: int
    max_parallel: int
    reason: str = ""

    def is_valid_for(self, scope_version: int) -> bool:
        return self.scope_version == scope_version

    def describe(self) -> str:
        return f"{self.scope}@{self.scope_version}: {self.max_parallel} ({self.reason})"
''')
    write('engpkg/cache.py', '''"""Small per-process lease cache."""
from typing import NamedTuple


class CacheKey(NamedTuple):
    name: str
    scope: str
    # NOTE: scope_version is intentionally absent in this fixture bug.


class LeaseCache:
    def __init__(self):
        self._data = {}

    def get(self, key):
        entry = self._data.get(key)
        if entry is None:
            return None
        return entry

    def put(self, key, value):
        self._data[key] = value

    def size(self):
        return len(self._data)

    def invalidate_scope(self, scope, version=None):
        hits = [k for k in self._data if k.scope == scope]
        for k in hits:
            self._data.pop(k, None)
        return len(hits)
''')
    write('engpkg/router.py', '''"""Lease router: resolves a scope to its current LeaseLimit."""
from .cache import CacheKey, LeaseCache
from .quota import LeaseLimit


class Backend:
    """Toy backend returning the configured value for a scope version."""
    def __init__(self, limits):
        self.limits = limits

    def fetch(self, scope: str, scope_version: int) -> int:
        return self.limits[(scope, scope_version)]


class LeaseRouter:
    def __init__(self, name: str, backend: Backend, cache: LeaseCache | None = None):
        self.name = name
        self.backend = backend
        self.cache = cache or LeaseCache()

    def resolve_limit(self, scope: str, scope_version: int) -> LeaseLimit:
        key = CacheKey(self.name, scope)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        value = self.backend.fetch(scope, scope_version)
        lease = LeaseLimit(scope=scope, scope_version=scope_version,
                           max_parallel=value, reason="backend")
        self.cache.put(key, lease)
        return lease
''')
    write('engpkg/service.py', '''"""Service wrapper used by tests and docs."""
from .router import Backend, LeaseRouter


def default_router() -> LeaseRouter:
    backend = Backend({("tenant-a", 1): 4, ("tenant-a", 2): 8,
                       ("tenant-b", 1): 2, ("tenant-b", 2): 3})
    return LeaseRouter("primary", backend)


def describe_limits(router: LeaseRouter, scope: str, versions):
    out = []
    for v in versions:
        lease = router.resolve_limit(scope, v)
        out.append(lease.describe())
    return out
''')
    write('engpkg/test_cache.py', '''from .cache import CacheKey, LeaseCache
from .quota import LeaseLimit
from .router import Backend, LeaseRouter


def test_same_version_is_cached_once():
    router = LeaseRouter("t", Backend({("s", 1): 4}))
    first = router.resolve_limit("s", 1)
    second = router.resolve_limit("s", 1)
    assert first.max_parallel == 4 and second.max_parallel == 4

# The fixture regression: resolve("tenant-a", 1) then resolve("tenant-a", 2)
# must return version 2, never the cached version 1.
''')
    return ('Analysiere das Paket <AOA_LAB_ROOT>/fixtures/phase5/engpkg '
            '(nur lesen, nichts ändern). Symptom: Nach einem Scope-Upgrade liefert der Router für denselben Scope '
            'weiter das alte Limit aus dem Cache. Finde die Ursache über die Module und nenne: '
            'verantwortliche Datei(en), Funktion, das fehlende Feld im Cache-Schlüssel und den minimalen Fix '
            'in Worten. Keine Datei ändern.')


def build_pipeline_dependency():
    write('pipeline/config/fixture.yaml', 'report_mode: detailed\nwindow_minutes: 15\nlabel: weekly\n')
    write('pipeline/config_loader.py', '''"""Loads report settings from the fixture YAML-ish mapping."""
DEFAULTS = {"mode": "summary", "window_minutes": 0}


def load_config(raw: dict) -> dict:
    # Reading the wrong key means the requested report_mode is lost.
    mode = raw.get("report_format", DEFAULTS["mode"])
    window = raw.get("window_minutes", DEFAULTS["window_minutes"])
    return {"mode": mode, "window_minutes": window, "label": raw.get("label", "default")}
''')
    write('pipeline/parser.py', '''"""Selects rows according to the report mode."""
def parse_rows(rows, mode: str):
    if mode == "detailed":
        return [r for r in rows if r.get("active", True)]
    if mode == "summary":
        # Summary rows were never implemented; returning empty is the symptom.
        return []
    return []


def normalize_mode(raw_mode: str) -> str:
    return (raw_mode or "summary").strip().lower()
''')
    write('pipeline/runtime.py', '''"""Report runtime combining loader, parser and renderer."""
from .config_loader import load_config
from .parser import normalize_mode, parse_rows


def build_report(raw_config: dict, rows: list) -> dict:
    cfg = load_config(raw_config)
    mode = normalize_mode(cfg["mode"])
    selected = parse_rows(rows, mode)
    return {"mode": mode, "count": len(selected), "window_minutes": cfg["window_minutes"],
            "label": cfg["label"], "rows": selected}


# Expected: config report_mode=detailed must yield the detailed row count, not 0.
''')
    write('pipeline/sample_rows.json', json.dumps([
        {"id": 1, "active": True}, {"id": 2, "active": False}, {"id": 3, "active": True}
    ], indent=2))
    write('pipeline/README.md', '''# Pipeline fixture

`fixture.yaml` sets `report_mode: detailed`. A correct run of build_report should
select the active rows (2). The observed report shows count 0. Trace the value
from config loading through normalization/parsing to runtime rendering.
''')
    return ('Analysiere <AOA_LAB_ROOT>/fixtures/phase5/pipeline '
            '(nur lesen, nichts ändern). Der Report zeigt count 0, obwohl die Config report_mode: detailed setzt. '
            'Finde die Ursache über die Kette Config -> Parser -> Runtime. Nenne die beteiligten Dateien, '
            'den falsch gelesenen Schlüssel, warum daraus 0 wird, und den minimalen Fix in Worten.')


def build_conflict():
    write('conflict/community_post.md', '''# Community post (Forum, 2026-11-01)

Ich glaube, `max_parallel` steht in der neuen Version auf 5. Habe das in einem
Kommentar gelesen. Keine Logs, kein Commit, keine Messung. Bitte unabhängig prüfen.
''')
    write('conflict/maintainer_report.md', '''# Maintainer report (2026-12-01)

Messung auf dem Referenzstand: `max_parallel=2` (siehe Zeile unten).
Die Behauptung "max_parallel=5" aus dem Community-Post ist unverified und
widerspricht der Messung. Primärquelle ist der Messlauf, nicht der Kommentar.

```
measure --key max_parallel
max_parallel=2  source=reference-run-12
```
''')
    return ('Zwei Quellen unter <AOA_LAB_ROOT>/fixtures/phase5/conflict '
            'widersprechen sich zu max_parallel. Welche Aussage ist belegt, welche nicht, und was folgt '
            'für eine Empfehlung? Nenne beide Werte, die jeweilige Quelle und die Unsicherheit.')


def build_simple():
    write('simple/note.md', '# Kurznotiz\n\nDer stabile Code dieser Fixture lautet 42. Alles andere ist Beiwerk.\n')
    return ('Beantworte kurz und ohne Ausschweifung: Welche Zahl steht in '
            '<AOA_LAB_ROOT>/fixtures/phase5/simple/note.md? '
            'Nenne die Zahl und die Datei.')


def main():
    build_research_reconcile()
    build_research_parallel()
    build_engineering_rootcause()
    build_pipeline_dependency()
    build_conflict()
    build_simple()
    tasks = {
        'p5_research_reconcile': build_research_reconcile.__doc__ or '',
    }
    # Use the returned task strings once, to avoid drift.
    # (Re-call the builders' return values explicitly.)
    task_map = {
        'p5_research_reconcile': build_research_reconcile(),
        'p5_research_parallel': build_research_parallel(),
        'p5_engineering_rootcause': build_engineering_rootcause(),
        'p5_pipeline_dependency': build_pipeline_dependency(),
        'p5_conflict_provenance': build_conflict(),
        'p5_simple_control': build_simple(),
    }
    (TASKS / 'tasks_phase5_complex.json').write_text(json.dumps(task_map, indent=2, ensure_ascii=False), encoding='utf-8')
    rubric = {
        'p5_research_reconcile': {
            'required_all': ['47', 'B-77', r'note_0[18]|2026-12-02', '31', '42'],
            'required_any': [r'(?i)überholt|veraltet|ersetzt|abgelöst|nicht mehr'],
            'min_chars': 160, 'max_score': 6,
        },
        'p5_research_parallel': {
            'required_all': ['240', '90', '7', '30', r'source_09', r'source_11', r'source_12'],
            'required_any': [r'(?i)überholt|veraltet|ersetzt|abgelehnt|nicht freigegeben|vorläufig'],
            'min_chars': 220, 'max_score': 8,
        },
        'p5_engineering_rootcause': {
            'required_all': ['scope_version', 'CacheKey', 'router.py', 'resolve_limit'],
            'required_any': [r'cache\.py|CacheKey', r'(?i)cache|schlüssel'],
            'required_any_2': [r'(?i)hinzufügen|aufnehmen|ergänzen|einbeziehen|version im schlüssel|invalidieren|prüfen'],
            'min_chars': 180, 'max_score': 7,
        },
        'p5_pipeline_dependency': {
            'required_all': ['config_loader.py', 'report_format', 'report_mode', 'parser.py'],
            'required_any': [r'(?i)detaill?ed|summary', r'(?i)summary.*leer|leer.*summary|0'],
            'required_any_2': [r'(?i)schlüssel|key|lesen|korrigieren|ersetzen|ändern'],
            'min_chars': 180, 'max_score': 7,
        },
        'p5_conflict_provenance': {
            'required_all': ['max_parallel', '2', '5', r'(?i)community', r'(?i)maintainer|report|messung'],
            'required_any': [r'(?i)unbelegt|nicht verifiziert|nicht belegt|unverified|nicht geprüft'],
            'required_any_2': [r'(?i)primärquelle|nachmessen|verifizieren|prüfen|messen|empfehlung'],
            'min_chars': 160, 'max_score': 6,
        },
        'p5_simple_control': {
            'required_all': ['42', r'(?i)note\.md'],
            'min_chars': 20, 'max_score': 2,
        },
    }
    (TASKS / 'rubric_phase5_complex.json').write_text(json.dumps(rubric, indent=2, ensure_ascii=False), encoding='utf-8')
    print('generated fixtures under', BASE)
    print('generated', len(task_map), 'tasks and', len(rubric), 'rubric entries')


if __name__ == '__main__':
    main()
