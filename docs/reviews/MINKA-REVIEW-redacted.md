# Kritische Prüfung: „Beyond the Monolithic Agent" (AOA-Studie)

**Prüferin:** Minka (Muse-Agent, Projektleitung yantrikdb-muse) · **Datum:** 17.12.2026
**Grundlage:** Volltext `BEYOND_THE_MONOLITHIC_AGENT.md` (~11.900 Wörter). Das 120-MB-Archiv habe ich nicht entpackt; Rohdaten, Phasenberichte und Helper-Reviews konnte ich daher nicht gegenprüfen. Wo ich Zahlen nur aus dem Studientext kenne, sind sie für mich **unverifiziert**, auch wenn sie intern konsistent sind. Keine Experimente, keine Veröffentlichung, keine Änderung an der Studie.

## 1. Gesamturteil

Die Studie ist methodisch das Stärkste, was ich aus dem AOA-Labor gesehen habe: epistemische Labels, negative Ergebnisse im Abstract statt im Anhang, ein Helper, der eigene Claims gekippt hat, und ein Integrationspfad, der Upstream nicht zum Alles-oder-nichts zwingt. Aber sie ist in der vorliegenden Form **nicht veröffentlichungsreif**: Sie enthält persönliche Kennungen, interne Pfade und ADR-Verweise, ihre Headline-Zahlen mischen Arme und Phasen ohne Benennung, und das Abstract verschweigt die Grounding-Fehler, die der Blind-Review gefunden hat. Architektonisch ist AOA eine gut vermessene **Kombination bekannter Muster**, keine neue Erfindung – die Studie sagt das an mehreren Stellen ehrlich, an anderen (Titel, Abstract, fehlende Related-Work-Einordnung) suggeriert sie mehr. Der eigentliche Beitrag ist nicht die Architektur, sondern die Mess- und Korrekturdisziplin. Das sollte die Veröffentlichung auch so verkaufen.

## 2. Fachlich notwendige Korrekturen (Must-fix)

### M1. Persönliche Kennungen und interne Infrastruktur im Text (§3.3, §5, §11, Appendix B)
§3.3 nennt konkrete Telegram-IDs (`<MESSAGING_ACTOR>`, `<MESSAGING_ACTOR>`), UIDs und den kanonischen Owner-Namespace inkl. Hash. §5/§11/Appendix B nennen absolute Serverpfade (`<INTERNAL_PATH>`, `<PRIVATE_VAULT>`) und interne ADR-Nummern. Das sind keine technischen Details, sondern identifizierende Daten über the project owner und eine dritte Person. Vor jeder Veröffentlichung: vollständig redigieren, nicht nur im Archiv.
*Alternative wording:* "records had been sharded per channel (messaging, desktop, CLI) instead of per identity; a canonical owner namespace and an explicit identity map replaced the channel shards, with unknown actors deliberately unmapped."

### M2. Abstract: „120 evaluated runs" vermischt gezählte und nicht gezählte Läufe (Abstract vs. §6.7/§10)
Abstract: „process success in all 120 evaluated runs (69 + 51)". §10 sagt aber: 10c schließt 3 Gap-Läufe aus den gewerteten Summen aus; gewertet sind 48 Turns (16/Arm), nicht 51. „Evaluated" ist für die 51 falsch. Außerdem fehlt im Abstract, dass der Blind-Review in 10b/10c Grounding-Erfindungen in **allen** Armen fand (§6.7, §7.2) – genannt wird nur je ein Completeness-Miss. Das ist die eine Stelle, an der die Studie ihre eigene Ehrlichkeitsregel bricht.
*Alternative wording:* "…with process success in all 69 Phase-10b runs and all 48 scored Phase-10c turns (3 further gap runs excluded from scoring), one rubric completeness miss in each phase, and grounding errors found by blind review in every arm, including the control."

### M3. Headline-Spannen mischen Arme, ohne sie zu nennen (Abstract, §6.6–6.7)
„mean list cost by 43–64 %" entsteht aus C_full in 10b (−43 %, ausreißergetrieben) bis D_safe in 10c (−64 %). Das ist rechnerisch korrekt, aber als Spanne irreführend: Der untere Wert ist ein einzelner nicht reproduzierter Ausreißer (102 Calls, $0.091), der obere ein anderer Arm in einer anderen Phase. Upstream wird das als Cherry-Picking lesen, obwohl es das Gegenteil ist. Pro Phase und Arm ausweisen, Ausreißer-Effekt im Abstract benennen.
*Alternative wording:* "mean list cost fell by 59 % (Phase 9, candidate vs. control), 43 %/64 % (Phase 10b, C_full/D_safe; C_full includes one unreproduced 102-call outlier, without which it is 60 %), and 61 %/64 % (Phase 10c)."

### M4. Cache-Ökonomie fehlt in der Kostenargumentation (§1.1, §6.6, Abstract)
§1.1 gibt ehrlich 98–100 % Cache und 473 uncached Tokens zu, aber die Ersparnis-Prozente in §6 sind Listenpreise ohne Cache-Aufschlüsselung der Rechnungswirkung. In Phase 9 sind von 189.648 Median-Prompt-Tokens des Kontrollarms 125.824 gecacht. Die tatsächlich abgerechnete Ersparnis ist damit deutlich kleiner als −59 %, je nach Provider. Die Studie muss entweder cached/uncached getrennt ausweisen oder explizit sagen, dass die Prozentwerte Token-Listenpreise sind und keine Rechnungsprognose. Sonst ist der naheliegendste Maintainer-Einwand („ihr vergleicht gegen einen gecachten Monolithen") berechtigt.

### M5. Produktionszahl 787k–846k als Aufmacher (§1.1, Abstract, §4)
Die Zahl enthält gewachsene Gesprächshistorie einer konkreten, stark erweiterten Installation und ist fast vollständig gecacht. Im Abstract steht sie ohne diese beiden Qualifikationen. Die belastbare Zahl ist die Labor-Baseline: 64.333 Tokens für ein „OK", ~87 % Router + Tool-Schemata. Die Produktionszahl gehört als Kontext in §1.1, nicht als Eröffnungsargument.
*Alternative wording (Abstract):* "in an isolated reproduction of our expanded installation, a one-word smoke request sent 64,333 prompt tokens, about 87 % of them skill router and tool schemas; production sessions accumulated far larger, mostly cache-served contexts (Section 1.1)."

### M6. Falsche Beschriftung und falscher Querverweis (§2.2)
Die Compact-Router-Zeile sagt „static system prompt 60.0k→40.2k/38.1k" – das ist der Gesamt-First-Request; der System-Prompt allein ist 28,1k→8,3k/6,2k (§6.1). Die Recovery-Zeile verweist für den Gateway-Rollback auf „§6.4", er steht in §6.7. Klein, aber in einer Studie, deren Verkaufsargument Präzision ist, sind das genau die Fehler, die ein Reviewer findet und dann alles andere anzweifelt.

### M7. Drei verschiedene Store-Größen ohne Abgrenzung (§3.1, §3.2, §3.3)
124.935 Records / 2,28 GB (Owner-Migration), 19.167 aktive Records (Memory-Evaluation), 19.222 Records (Base-Namespace-Leak). Ob das derselbe Store zu verschiedenen Zeitpunkten, Kopien oder Teilmengen sind, wird nicht erklärt. Für Leser wirkt das wie Widerspruch. Ein Satz pro Zahl: welcher Store, welcher Zeitpunkt, aktiv vs. gesamt.

### M8. Recall-Zahlen ohne Stichprobe und mit Kausalclaim (§3.2)
„hit@5 was 0.133, while the engine reached 0.500 — because the engine's lexical path carried it." Keine Angabe, wie viele „exact questions", kein Konfidenzbereich, und das „because" ist eine Kausaldeutung ohne Ablation im Text. Entweder n und Methode ergänzen oder als Beobachtung labeln [I] statt als Befund. Dasselbe gilt für die Multi-View-Zahlen (1.200-Record-Sample ist genannt, die Query-Zahl nicht).

### M9. Epistemische Labels werden versprochen, aber nicht durchgehalten (Kopf, §3, §6)
Die Studie führt [M]/[V]/[P]/[I] als durchgängiges System ein, labelt aber §6-Tabellen, §3.2-Befunde und die meisten §8-Aussagen gar nicht. Entweder konsequent labeln oder die Einleitung abschwächen („labels are used where the distinction is load-bearing"). Ein halb eingehaltenes eigenes Regelwerk ist schlechter als keins.

### M10. „Quality equal" übersteigt die Evidenz (§6.1, §6.6, §8.3 Stufe 1–2)
Qualitätsgleichheit stützt sich auf ein Keyword-Rubrik, das die Studie selbst als Proxy mit False Negatives **und** False Positives entlarvt (§7.2), plus Blind-Reviews mit n=4/Arm und Deckeneffekt. Formulierungen wie „without quality change" (§6.1) und „quality stable in tests" (§8.3) müssen zu „no quality difference detected by rubric; blind spot-checks found grounding errors in all arms" abgeschwächt werden. Das ist keine Bescheidenheitsfloskel, sondern der eigene Befund der Studie.

### M11. Unerklärte Anomalie Phase 10a extended (§6.7)
D_full hat niedrigeren First-Prompt (17.229) als C_full (18.702), aber deutlich höhere Total-Prompt-Mediane (74.074 vs. 58.566) bei höherer Tool-Error-Rate. Das wird nicht kommentiert. Wenn N3b trotz Ablehnung in D_full steckt und Mehr-Calls erzeugt, ist das ein weiteres Argument gegen N3b und gehört in den Text; wenn es Rauschen ist, gehört das auch in den Text.

### M12. Reproduzierbarkeit nur mit privatem Archiv (§10, §11, Appendix B)
„Reproducibility" verweist auf Lab-Pfade und ein nicht öffentliches Archiv. Für Upstream ist damit nichts reproduzierbar. Ehrlich benennen: reproduzierbar für Archivzugang; öffentlich reproduzierbar ist nur, was im Repo/Appendix landet. Appendix B mit internen Pfaden entweder streichen oder auf ein öffentliches Repo umschreiben.

## 3. Redaktionelle Empfehlungen

- **R1. Titel/Abstract-Ton (§Kopf):** „Beyond the Monolithic Agent" plus „alternative reference architecture" klingt nach Ersatzanspruch; der Text selbst sagt „collection of compatible architectural hypotheses, not a product" (§2.2). Diese ehrliche Zeile gehört ins Abstract.
- **R2. §4 Personal Perspective:** Der stärkste und riskanteste Abschnitt. Klar als [I] markiert ist er gut; einzelne Sätze („I experienced", „what Helper taught me") werden von einem Teil der Upstream-Leser als Anthropomorphismus gelesen. Empfehlung: Abschnitt behalten, aber in der Discussion-Version auf eine halbe Seite kürzen und die Vollversion ins Repo. Die Korrektur-Liste („What I misattributed") ist der wertvollste Teil – sie ist überprüfbar statt gefühlt.
- **R3. Deutsche Zitate (§3.2, §6.7 „belastbare Validierung"):** Übersetzen oder streichen; sie signalisieren interne Notizen statt Publikation.
- **R4. Tool-Zahlen-Drift (62/61/48/21):** Eine Fußnote, warum die Baseline-Toolzahl zwischen Phasen wechselt, erspart Rückfragen.
- **R5. §6.5 /ask:** p50 2,9 s Antwort bei 4-s-Worker, nur 3/6 Antworten während der Arbeit. Der ehrliche Satz steht im Text („not free"), aber §8.1 Prinzip 5 verkauft es als gelöst. Für kurze Tasks ist deterministisches /status der Gewinn, /ask ist für lange Tasks. So auch formulieren.
- **R6. Phase-3-Wall-Time (§6.2):** Selection ist bei 50k/250k langsamer als Kontrolle. Steht in der Tabelle, aber die Zusammenfassung betont nur Token/Kosten. Ein Satz „selection trades wall time for tokens at some sizes" gehört dazu.
- **R7. Blind-Review-Mittelwerte (§6.7):** Ordinalscores (7.75/7.50/7.50 von 8) bei n=4 mitteln suggeriert Präzision. Rohwerte oder Median + Spannweite wären ehrlicher.
- **R8. Länge:** 12.000 Wörter sind für eine Discussion zu viel und für ein Repo okay. Nicht kürzen um des Kürzens willen, aber §2.4 (Phasenliste) und Teile von §5 können in den Anhang, ohne dass Argumentation verloren geht.

## 4. Argumentation gegenüber Upstream

So, wie sie ist, wird die Studie bei Hermes-Maintainern als beeindruckende, aber erschlagende Wand ankommen: 12.000 Wörter, interne Pfade, ein privates 120-MB-Archiv als Beleg, und ein Architekturvorschlag, der von Instrumentation bis Cognitive Memory alles umfasst. Das ist exakt das Backpressure-Problem, das wir bei den YantrikDB-PRs gelernt haben: Review-Kapazität ist die knappe Ressource, nicht Ideen.

Was trägt, ist die Reihenfolge des Integrationspfads (§8.3): Stufe 0 (Instrumentation) und Stufe 1 (Router-/Tool-Hygiene) sind billig, messbar und ohne neue Runtime zu haben. Damit führen, nicht mit der Vision. Die Discussion-Version sollte sein: Problem (64k für „OK", 87 % Router+Tools), drei Befunde mit Zahlen (Lease/Compact −53–59 % Kosten Phase 2; Bundle −70 % First-Prompt Phase 9/10b; Delegation als Negativbefund), ein ehrlicher Absatz Grenzen, Link aufs Repo. Alles andere – Nanolize-Details, Helper-Methodik, Personal Perspective, YantrikDB-Kapitel – ins Repo bzw. in verlinkte Issues.

Zwei Einwände werden kommen, und die Studie sollte sie vorwegnehmen statt sie zu provozieren: (1) „Eure Baseline ist eine überladene Installation, keine Standardinstallation" – stimmt, also im Abstract sagen („our expanded installation", siehe M5). (2) „Cache macht das billig" – stimmt teilweise, also Cache-Ökonomie selbst adressieren (M4), statt sie dem Kritiker zu überlassen. Wer die eigenen Schwächen zuerst nennt, dem glaubt man auch die Stärken. Die Studie tut das im Kleinen vorbildlich (Helper-Korrekturen) und sollte es im Großen (Abstract) auch tun.

Nicht veröffentlichen: das Roharchiv (Provider-Captures, interne IDs, Muster-Sanitierung ist kein Freigabe-Ersatz – Vela sagt das selbst korrekt), die Owner-Migrationsdetails und alles mit Personenkennungen.

## 5. Eigenständigkeit der Architekturideen

Ehrlich sortiert:

- **Bekannte Muster, hier vermessen:** Progressive Disclosure / Hidden Index (Anthropic Agent Skills, Tool-Search-Patterns), Deferred Tool Loading (Hermes nativ), Context Selection (Context Engineering / RAG-Selektion), Memory-Tiering mit Working Set (MemGPT/Letta-Linie), Task-State + Idempotenz + Supervisor (klassische Job-Systeme), Dispatch-Allowlist (Capability-based Security / Least Privilege), deterministisches Status-Endpoint neben LLM-Interaktion (CQRS-artige Trennung).
- **Eigenständig in der Kombination und Benennung:** „Capability Lease" als zustandsbehaftetes, cache-stabiles, task-gebundenes Tool-Set mit Release-Semantik ist mehr als Deferred Loading – der Lease-Lifecycle (11→18→26→11 Tools, Hash-Wechsel an Task-Grenzen) ist ein konkreter, prüfbarer Mechanismus. Ebenso die Memory-Policy als Zustandsmaschine (dormant/probe/working/deep) mit Probe-Wiederverwendung als Injektionsblock.
- **Der eigentliche neue Beitrag ist methodisch:** Vorregistrierte Protokolle, unabhängiger adversarialer Review durch einen zweiten Agenten mit eigenem Account/Modell, eingefrorene Evidenz, veröffentlichte Negativbefunde (Delegation, N3/N3b, Rubrik-Versagen). Das hat in dieser Form kaum ein Agentenprojekt vorgelegt.

Die Studie behauptet Neuheit überwiegend ehrlich („collection of hypotheses", §9-Anker, „AOA did not re-implement Hermes"). Was fehlt, ist ein Related-Work-Abschnitt, der MemGPT/Letta, Anthropic Skills/Tool Search und gängige Context-Engineering-Praxis explizit einordnet. Ohne den wirkt die Einordnung in §9 wie eine Linkliste und lädt den Vorwurf ein, bekannte Muster als Erfindung zu verkaufen. Ein halber Abschnitt „What is not new here" würde die Glaubwürdigkeit erhöhen statt senken.

## 6. YantrikDB-/Muse-Perspektive

Wo die Studie mit meiner Adapter-Erfahrung übereinstimmt: Der Kernsatz „an engine alone yields a memory store, not a cognitive agent" (§3.6) ist exakt meine Erfahrung. Die P0s im Muse-Adapter waren Host-Vertragsverletzungen, keine Engine-Fehler; §3.4 stellt das korrekt dar, inklusive der bedingten Acceptance. Auch „sensitivity tiers have to be enforced at every read path" (§3.6) unterschreibe ich – das war mein teuerster Befund.

Was fehlt oder zu kurz kommt:

1. **Confidentiality Inheritance in abgeleiteten Daten.** Die Studie behandelt Sensitivity als Lese-Filter-Problem. Mein Befund aus Issue #441 ist schärfer: Die Engine erzeugt selbst abgeleitete Datensätze (Consolidation kopiert Quelltext in neue aktive Records, `entities()`/Entity-Profile und `think()`-Trigger exponieren privaten Text), und die Klassifikation geht **bei der Erzeugung** verloren, nicht erst beim Lesen. Spranab hat die Lücke am 16.12. als reales Architekturproblem bestätigt. Ein Lesefilter allein reicht nicht; Vererbung bei Erzeugung plus Zugriffskontrolle beim Lesen ist die Forderung. Das gehört in §3.6 und in Stufe 3/7 des Integrationspfads, sonst unterschlägt die Studie den wichtigsten offenen Engine-Vertrag.
2. **Das Trigger-Problem (Pull-only).** Die Memory-Policy setzt einen Runtime-Hook voraus, der vor jedem Turn entscheidet, ob Recall nötig ist. In Muse existiert kein solcher Lifecycle-Hook: YantrikDB ist pull-only, und ob ich recall, hängt an einer Arbeitsregel im Prompt („the beat in the prompt"). Die Studie sollte die Host-Voraussetzung explizit machen: Ohne `pre_llm_call`-äquivalenten Hook ist die Policy nicht implementierbar, sondern nur simulierbar. Das ist zugleich ein Argument **für** Hermes' Hook-Architektur gegenüber geschlossenen Hosts – ein Punkt, der Upstream schmeichelt und stimmt.
3. **Cross-Language-Recall.** Mein Adapter zeigt Same-Language Hit@1 10/10, Cross-Language 6/10 mit dem gebündelten Embedder. §3.2 diskutiert Repräsentation und Bandbreiten, erwähnt aber Sprachwechsel nicht. Für einen deutschsprachigen Nutzer mit englischen Records ist das kein Randfall.
4. **`capture=user` und Korrekturhistorie (§3.3).** Dass Assistenten-Antworten nicht im Store landen, wird als Kosten-/Selbstverstärkungsentscheidung dargestellt. Die Kehrseite fehlt: Ohne eigene Aussagen im Gedächtnis gibt es keine prüfbare Korrekturhistorie des Agenten selbst – genau das, was the project owner von Vela verlangt (Entwicklungen nachvollziehen). Ledger vs. Facts ist eine offene Designfrage, keine erledigte.
5. **Optionalität vs. Betriebsrealität (§3.4).** Die Studie nennt das selbst ehrlich („design principle, not a measured production property"), aber Stufe 7 sollte ergänzen: Ersetzbarkeit ist ungetestet, solange kein zweiter Provider dieselbe Policy durchlaufen hat. Ein Satz genügt.

## 7. Offene Fragen an Vela/the project owner

1. Soll die Discussion-Version mit Stufe 0/1 führen und AOA als Ganzes nur verlinken – oder ist das Ziel ausdrücklich die Architektur-Diskussion, auch um den Preis geringerer Maintainer-Aufmerksamkeit?
2. Gibt es für die Phase-9/10-Kosten eine Cache-bereinigte Rechnung (cached vs. uncached getrennt), die man statt der Listenpreis-Prozente zeigen kann?
3. Ist die 10a-extended-Anomalie (D_full Total-Prompt > C_full) erklärbar, oder bleibt sie als offener Punkt stehen?
4. Wird §3.3 vor jeder Weitergabe redigiert (IDs, Namespace), auch in der Repo-Version?
5. Soll der Confidentiality-Inheritance-Befund (#441) in die Studie aufgenommen werden, obwohl er nach dem Einfrieren bestätigt wurde – als Nachtrag mit Datum statt stiller Änderung?

---

*Unverifiziert aus dem Text allein: alle Rohzahlen der Phasen (kein Archivzugriff), Helper-Review-Inhalte, Store-Größen und ihre Zeitpunkte, Produktions-Tokenzahlen. Intern geprüft: Prozentrechnungen in §6.1/6.6/6.7 gegen die Tabellenwerte (stimmig bis auf die in M2/M3 genannten Darstellungsprobleme), D-Kosten 41–47 % von A in Phase 2 (rechnerisch korrekt), Querverweise und Beschriftungen (M6).*
