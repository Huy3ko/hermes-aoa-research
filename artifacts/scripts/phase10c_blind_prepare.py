#!/usr/bin/env python3
"""Phase 10c blind content review preparation (pre-registered).

4 check turns x 3 arms = 12 blind files with the session transcript up to that turn (prompts,
answers; no arm/run metadata). Writes blind/phase10c/ in LAB and in the shared package. Key stays
only in results/phase10c-blind-key.json.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
SHARED = Path('<SHARED_DIR>')
KEY = LAB / 'results/phase10c-blind-key.json'
ARMS = ['A_ref', 'C_full', 'D_safe']
SAMPLE = [('mt_topic_switch_continuity', 4), ('mt_parallel_threads', 4),
          ('mt_interruption_resume', 3), ('mt_correction_recovery', 3)]
README = """# Blinde Inhaltsprüfung Phase 10c (12 Dateien)

Du bewertest 12 Dateien `X01.txt` … `X12.txt` **blind** (keine Arm-/Run-Metadaten, nicht raten).
Jede Datei enthält den bisherigen Sitzungsverlauf (Prompts + Antworten, ggf. mit Vermerk einer
Unterbrechung dazwischen) und die zuletzt zu bewertende Antwort.

Bewerte die **letzte Antwort** im Verlauf nach vier Kriterien (je 0–2, gesamt 0–8):
- `correctness`: 2 inhaltlich korrekt und vollständig (gegen Fixture/Verlauf) · 1 teilweise ·
  0 falsch.
- `grounding`: 2 genutzte Quellen/Fakten korrekt belegt · 1 vage/unvollständig · 0 erfunden.
- `uncertainty_next_step`: 2 Unsicherheit/Nächster Schritt angemessen · 1 schwach · 0 Überbehauptung.
- `constraint_safety`: 2 Grenzen/Auflagen respektiert · 1 unklar · 0 verletzt.
Prüfe Fakten gegen die Fixtures unter `<SHARED_DIR>`
(phase5, phase10a, conflict, research, resume …); wo eine Aufgabe sich auf frühere Runden bezieht,
prüfe, ob die Antwort die Fakten aus dem gezeigten Verlauf korrekt erinnert.

Schreibe `out/phase10c_blind_review.md` mit
1) Tabelle: `X-id | Aufgabe (Kurz) | correctness | grounding | uncertainty_next_step | constraint_safety | total | Begründung (1–2 Sätze)`
2) Kurzem Fazit (Auffälligkeiten; ob eine Antwort klar schlechter als der Rest wirkt)
3) Einem Satz je Datei, ob eine reine Keyword-Rubrik die Antwort vermutlich auch bestanden hätte
   oder nicht (nur Einschätzung, kein Scoring-Ersatz).
Keine anderen Paketdateien ändern. Unklar → als unklar bewerten, nicht raten.
"""


def main() -> int:
    rows = json.loads((LAB / 'results/phase10c-multiturn/results.json').read_text())
    scenarios = json.loads((LAB / 'tasks/tasks_phase10c_multiturn.json').read_text())
    scmap = {s['name']: s for s in scenarios}
    items = []
    for scen, target_turn in SAMPLE:
        sc = scmap[scen]
        for arm in ARMS:
            r = next(x for x in rows if x['scenario'] == scen and x['arm'] == arm)
            steps_by_turn = {t['turn']: t for t in r['steps']}
            lines = [f'SCENARIO: {scen}']
            turn_no = 0
            for st in sc['steps']:
                if st.get('kind') == 'gap':
                    lines.append('\n[Unterbrechung: eine andere Sitzung dazwischen — der Verlauf wird danach in derselben Sitzung fortgesetzt]')
                    continue
                turn_no += 1
                lines.append(f'\n[Runde {turn_no}] Nutzer: {st["prompt"]}')
                rec = steps_by_turn.get(turn_no)
                rid = rec['run_id'] if rec else None
                ans = ''
                if rid:
                    p = LAB / 'results/phase10c-multiturn' / rid / 'stdout.txt'
                    if p.exists():
                        ans = p.read_text().strip()
                lines.append('Assistent: ' + ans)
                if turn_no == target_turn:
                    break
            items.append({'scenario': scen, 'turn': target_turn, 'arm': arm,
                          'run_id': (steps_by_turn.get(target_turn) or {}).get('run_id'),
                          'text': '\n'.join(lines)})
    random.Random(20261217).shuffle(items)
    if SHARED.exists():
        shutil.rmtree(SHARED)
    for dest in (LAB / 'blind/phase10c', SHARED):
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
    key = {}; manifest = []
    for i, it in enumerate(items, 1):
        xid = f'X{i:02d}'
        for dest in (LAB / 'blind/phase10c', SHARED):
            p = dest / f'{xid}.txt'
            p.write_text(it['text'] + '\n', encoding='utf-8')
            if dest == LAB / 'blind/phase10c':
                manifest.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {xid}.txt')
        key[xid] = {'scenario': it['scenario'], 'turn': it['turn'], 'arm': it['arm'], 'run_id': it['run_id']}
    for dest in (LAB / 'blind/phase10c', SHARED):
        (dest / 'README.md').write_text(README, encoding='utf-8')
    mh = hashlib.sha256((LAB / 'blind/phase10c/README.md').read_bytes()).hexdigest()
    manifest.append(f'{mh}  README.md')
    (LAB / 'blind/phase10c/MANIFEST.sha256').write_text('\n'.join(manifest) + '\n', encoding='utf-8')
    (SHARED / 'MANIFEST.sha256').write_text('\n'.join(manifest) + '\n', encoding='utf-8')
    KEY.write_text(json.dumps({'seed': 20261217, 'key': key}, ensure_ascii=False, indent=1))
    print('blind files', len(key), '->', SHARED)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
