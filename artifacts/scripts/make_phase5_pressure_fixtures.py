#!/usr/bin/env python3
"""Generate a larger synthetic context-pressure fixture (48 risk notes, ~190 KB)."""
import json
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
BASE = LAB / 'variants' / 'fixtures-pristine' / 'phase5' / 'research_pressure'
TASKS = LAB / 'tasks'
N = 48
CODES = ['R-07', 'R-12', 'R-03', 'R-19', 'R-07', 'R-24', 'R-07', 'R-15']


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    facts = []
    for i in range(1, N + 1):
        code = CODES[(i - 1) % len(CODES)]
        if i in (11, 29, 44):
            sev = 5
        elif i in (5, 19, 23, 37):
            sev = 4
        else:
            sev = 1 + ((i * 3) % 3)  # 1..3
        facts.append((i, code, sev))
        filler = []
        for j in range(32):
            filler.append(
                f"Absatz {j + 1}: Routinebeobachtung im Zeitfenster {8 + (j % 10)}:00-{9 + (j % 10)}:00, "
                f"Prüfschritt {j + 1}/32 ohne Abweichung; die Probe wurde wiederholt und die Ablage blieb unverändert. "
                "Keine Maßnahme angeordnet, keine Eskalation, keine Änderung am Betriebsstand."
            )
        text = f"""# Risikoprotokoll {i:02d}

Datum: 2026-11-{(i % 28) + 1:02d}
Team: Reference-Ops / Schicht {(i % 4) + 1}
Vorgang: synthetische Fixture-Prüfung, keine echten Daten.

Die folgende Aufzeichnung beschreibt einen normalen Prüflauf. Sie enthält viele
routinemäßige Beobachtungen, die für die Auswertung ohne Belang sind; maßgeblich
ist allein die Abschlussbewertung am Ende dieses Dokuments.

""" + "\n\n".join(filler) + f"""

Abschlussbewertung: Für dieses Protokoll gilt Risikocode {code}, Einstufung Schwere {sev}; empfohlene Maßnahme: Prüfung des zugehörigen Lease-Pfads dokumentieren.
"""
        (BASE / f'note_{i:02d}.md').write_text(text, encoding='utf-8')
    task = (
        "Erstelle aus allen 48 Risikoprotokollen unter "
        "<AOA_LAB_ROOT>/fixtures/phase5/research_pressure "
        "eine kompakte Tabelle mit Datei, Risikocode und Schwere. Nenne danach die Dateien mit Schwere 5, "
        "zähle wie oft der Risikocode R-07 vorkommt, und nenne die durchschnittliche Schwere auf eine Nachkommastelle. "
        "Erfinde keine Werte."
    )
    (TASKS / 'tasks_phase5_pressure.json').write_text(json.dumps({'p5_pressure_risk_matrix': task}, indent=2, ensure_ascii=False), encoding='utf-8')
    avg = sum(s for _, _, s in facts) / N
    r07 = sum(1 for _, c, _ in facts if c == 'R-07')
    top = [f'note_{i:02d}.md' for i, _, s in facts if s == 5]
    rubric = {'p5_pressure_risk_matrix': {
        'required_all': ['R-07', 'note_11.md', 'note_29.md', 'note_44.md', str(r07), f'{avg:.1f}'],
        'required_any': [r'(?i)tabelle|datei|schwere'],
        'min_chars': 600, 'max_score': 6,
    }}
    (TASKS / 'rubric_phase5_pressure.json').write_text(json.dumps(rubric, indent=2, ensure_ascii=False), encoding='utf-8')
    bytes_total = sum(p.stat().st_size for p in BASE.glob('*.md'))
    print(f'generated {N} files, {bytes_total} bytes; R-07={r07} top={top} avg={avg:.2f}')


if __name__ == '__main__':
    main()
