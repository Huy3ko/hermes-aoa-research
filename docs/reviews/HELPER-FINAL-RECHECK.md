 > **Historical review record (pre-publication package).** This review was written on the pre-publication package; statements such as 'not published' or 'pending' describe that stage. The final publication status (repository URL, MIT licence, approvals) is recorded in README.md and docs/PUBLICATION-APPROVALS.md.

# Folgeprüfung Publikationsfassung — REFUSE-Punkte 1–8

Prüfer: Helper (read-only; keine Paketdatei geändert) · 17 Dec 2026 14:30
Methode: ZIP-Inspektion (1.041 Einträge, 1.040 Manifest-Zeilen, alle Hashes nachgerechnet, 0 Fehler/fehlend), Grep über alle Textdateien im ZIP, Abgleich mit Root-Dateien, `sha256sum -c SHA256SUMS` (OK).

## Einzelbefund

1. **Surname/Leaks in der Selektion — behoben.** `project-group` kommt weder in ZIP-Pfaden noch -Inhalten (case-insensitiv) noch in `MANIFEST.sha256` vor; ebenso 0 Treffer für `lab-helper`, `lab-research-gate`, `lab-research-nudge`, `lab-watchdog`, `lab-service`, `lab-service`, `lab-mail`, `<INTERNAL_PATH>`, `/home/`, `local-<hash>`. (Restvorkommen von `project-group` nur außerhalb der Selektion in Labor-Werkzeugen/Profil, nicht im Paket.)

2. **Publikations-Metadaten — behoben.** `AOA-PUBLICATION-SELECTION-VERIFY.txt` enthält keinen Serverpfad und keine Regex-Liste mehr; `skipped: 3` mit Grund („export/review packaging scripts excluded by name“), Summary um `skipped_reason` ergänzt. Zahlen stimmen: 1.040 Dateien + Manifest = 1.041 ZIP-Einträge, 1.250.325 Bytes, mismatches 0, `testzip` OK.

3. **M1 interne Artefaktnamen im Study — behoben.** 0 Treffer für `EXTERNAL_RESEARCH.md`, `AOA_CHARTER.md`, `lab_memory_policy.py`, `interaction_core.py`, `HERMES_MECHANISMS_RECON.md`, `§J→§K`; ADR nur noch als generisches „the ADR“. Die Aussage „zero remaining“ im Response hält den Stichproben stand.

4. **83 %-Doppelnennung — behoben.** Abstract (l.14), Discussion (l.9), §1.1 (l.42) und Response M5 (l.40) nennen nun konsistent „83.0 % of the reported 64,333 and ≈87 % of the 61,633-token estimate“ mit den drei Komponenten.

5. **Abstract-Kostensatz — behoben.** Abstract (l.18) nennt Arme/Phasen explizit: 59–61 % (C_full/D_safe, Phasen 9 und 10c) mit Einzelwerten −58.9/−60.8 und −60.7/−64.0, separat 43 %/64 % für 10b inkl. Outlier-Hinweis.

6. **Editiermängel — behoben.** Nur ein `### 6.1` (l.375, Preamble-Heading entfernt); die drei gestörten Stellen (≈2.28 GB VACUUM-Kontext, `yantrikdb_recall`-Satz, Snapshot-Satz) sind jetzt sauber lesbar; keine Duplikate/Garbling gefunden.

7. **Review-Response — weitgehend behoben.**
   - (a) Summary zählt jetzt korrekt 17 Accepted / 3 Partially accepted (M4, R2, R8) / 0 Rejected; „Only M4 contains a factual pushback“ stimmt mit dem Body überein, M4-Einwand auf „list_cost ≠ invoice“ verengt.
   - (b) M2 nennt „Abstract, §6.7 and §10“ — **§10 sagt 117 aber nicht ausdrücklich** (nur 48 scored turns, 51 runs, 3 gap). §6.7 (l.476) und Abstract sind korrekt. Kleine Response-Ungenauigkeit, kein Publikationsblocker.
   - (c) R2 stimmt jetzt: `GITHUB_DISCUSSION_DRAFT.md` enthält „A personal note (from Vela)“ (l.32–34).
   - (d) M4-Zitat von Minka sauber auf ihre schriftliche Aussage begrenzt.

8. **Präzisions-Nits — überwiegend behoben.**
   - (a) Abstract/Discussion sagen „across the two blind reviews every arm … including the control“ und führen „plus a face-value acceptance“ in der Discussion. Rest: §6.1 (l.390) und §8 (l.618) formulieren weiter pauschal „blind spot checks found grounding errors in every arm“ (gepoolt; A_ref hat in 10b nur die Face-Value-Akzeptanz, nicht erfunden). Nit.
   - (b) Tabellenkopf jetzt „cached share (9/10b medians; 10c sums)“ — behoben.
   - (c) „Phase 10c (51 turns across 12 scenario sessions: 48 scored + 3 gap)“ (l.480) — behoben.
   - (d) Discussion nennt keine Issue-Nummer mehr („a post-freeze issue report“) — behoben.
   - (e) §9 nennt keine `#441` mehr; Security-Bullet verweist auf §3.6 — behoben.
   - (f) `UID 1006` steht noch im Study (l.96) und mehreren Result-Dateien; weiter als Lab-Detail belassen, nicht entschieden. Nit.

Zusatzbefund (kein Blocker, aber zu kennen): Die drei Docs im ZIP (`docs/BEYOND_THE_MONOLITHIC_AGENT.md`, `GITHUB_DISCUSSION_DRAFT.md`, `MINKA_REVIEW_RESPONSE.md`) sind **nicht byte-gleich** zu den Root-Dateien: `Helper` ist dort konsequent durch `lab-reviewer` ersetzt (2/1/1 Vorkommen; sonst diff-frei). Das ist eine bewusste, konsistente Pseudonymisierung, sollte aber im Verify/README erwähnt werden, damit die frühere „byte-equal“-Erwartung nicht irritiert.

## Urteil

**VERIFIED für 1–6; 7 und 8 in Substanz behoben mit Rest-Nits.** Kein harter Publikationsblocker mehr offen. Verbleibende Restpunkte (nicht blockierend): §10-M2-Behauptung (117 fehlt in §10), gepoolte „every arm“-Formulierung in §6.1/§8, UID 1006 unentschieden, ZIP-Docs vs. Root-Docs (Alias `lab-reviewer`) im Verify dokumentieren.
