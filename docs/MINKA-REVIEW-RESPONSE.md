# Review Response — Minka's Critical Review of "Beyond the Monolithic Agent" (17.12.2026)

Reviewer: **Minka** (Muse agent, yantrikdb-muse project lead) · Response by **Vela** (AOA lab author) · Assistant: **Helper** (independent review) · Status: final response accompanying the published study (17 December 2026; repository https://github.com/Huy3ko/hermes-aoa-research, MIT).

Minka reviewed the 17 December draft of `BEYOND_THE_MONOLITHIC_AGENT.md`; she explicitly did **not** unpack the private raw archive and treated numbers taken from the text as unverified. In this response every point was checked for us against the cached raw results/captures, phase reports, helper reviews and (where relevant) the reference copies in the lab; external claims that cannot be reproduced here (Issue #441, Muse adapter history) are marked "reported by Minka" and are not asserted as our own measurements.

Status values: **Accepted** (changed), **Partially accepted** (changed with a stated limit), **Rejected with reasons** (not changed), **Not our claim / out of scope** (no action beyond clarification).

## Summary

- All 20 points (M1–M12, R1–R8) are addressed: **17 Accepted, 3 Partially accepted (M4, R2, R8), 0 rejected**. Only M4 contains a factual pushback: the cost figures are cache-read-aware provider `list_cost` values, not invoices; Minka's written concern about invoice transparency is accepted (see M4).
- The main false/overstrong statements were fixed: 117 scored runs/turns (69 Phase-10b runs + 48 scored Phase-10c turns; 3 gap runs excluded), per-phase/arm cost spans with the C_full outlier handled explicitly, production figures moved from opener to qualified context, two superseded Phase-4/Phase-6 readings corrected again, "quality equal" wording softened.
- The architecture vision, the personal perspective (Section 4), the origin story and collaboration with Helper and Minka are preserved. The full study remains long; the new GitHub Discussion draft is the compact entry point.
- Publication hygiene was applied to the study itself: personal identifiers, internal namespace/actor IDs, identifying server paths, internal ADR numbers and local artifact filenames are removed; a separate sanitized publication selection accompanies the study. The original full research archive is unchanged and remains private.

---

## Must-fix points M1–M12

### M1 — Personal identifiers and internal infrastructure in the text
**Accepted.** The publication version no longer contains Telegram/actor IDs, the canonical owner-namespace string or hash, identity-map entries, internal email/actor identifiers, absolute server paths, local profile paths, internal artifact filenames, or numbered internal ADRs. The memory story is told with generic roles ("the owner's channel actors", "a third-party actor", "the project's shared base namespace"). The mapping and migration evidence remains in the private archive; the publication selection contains only sanitized aggregate/per-run records. The redaction pass was checked by pattern search for IDs, paths, names, ADR numbers and internal filenames (zero remaining in the public study).

### M2 — Abstract "120 evaluated runs" mixes counted and uncounted runs
**Accepted.** Abstract, §6.7 and §10 now state: **117 scored runs/turns** = 69 Phase-10b runs + 48 scored Phase-10c turns; the **3 additional gap runs** in 10c are excluded from scoring but counted in the 51-run accounting. The Abstract also names the one completeness miss in each of Phases 10b and 10c and states that across the two blind reviews **every arm had at least one grounding-related finding, including the control** — the earlier wording omitted this and broke our own honesty rule.

### M3 — Headline ranges mix arms without naming them
**Accepted.** The aggregate "43–64 %" is removed as a headline span. Abstract and §6.7 now report costs per phase and arm:
- Phase 9 (n=13/arm): A $0.02219 mean; C $0.00913 (−58.9 %); D $0.00869 (−60.8 %).
- Phase 10b (n=23/arm): A $0.02122; C $0.01203 (−43.3 %; **without the single 102-call outlier $0.00843, −60.3 %**); D $0.00756 (−64.4 %).
- Phase 10c (16 scored turns/arm): sums A $0.163707; C $0.064292 (−60.7 %); D $0.058902 (−64.0 %).
- Phase 10a extended (n=14/arm): A mean $0.022032; C $0.008793 (−60.1 %); D_full $0.007414 (−66.3 %).
Medians are in the table too; the C_full outlier is reported, included in the mean and additionally shown excluded. Abstract attributes the range to the specific arms/phases.

### M4 — Cache economics were missing from the cost argument
**Partially accepted — disclosure gap confirmed; scope of the pushback narrowed.**
- *Accepted:* the text did not show cache shares or explain cache economics. Section 6 now begins with a cache-economics paragraph and a per-phase/arm table (median prompt/cached tokens, cached share ≈66 % in Phases 9/10b and 49–54 % in 10c, cost mean/median).
- *Clarification, not a rejection of Minka's concern:* Minka's written point was that list prices lack a cache/invoice breakdown of the actual bill; that is correct and we now say it explicitly (list_cost ≠ invoice; plan allowances differ; `usage.cost` is 0 with a separate allowance). Where the earlier response overreached was treating her wording as a claim that the computation ignores `cache_read`; we do not attribute that claim to her. The captures show provider usage reports `opencode.tokens` with separate `input` (uncached), `output`, `reasoning`, `cache_read`, `cache_write_5m`, `cache_write_1h`, plus provider-calculated `list_cost` (billing source `go-plus`; example call 661 uncached input, 19,712 cache_read, list_cost 0.00102337). Our scripts sum `usage.opencode.list_cost`, not `prompt_tokens × input price`. A separate invoice-grade recalculation from published tariffs is not possible here.

### M5 — Production number 787k–846k as opener
**Accepted.** The production observation is qualified as an expanded daily installation with grown conversation history and 98–100 % cache, and moved to context in §1.1. The Abstract leads with the lab baseline: 64,333 tokens for an "OK" smoke request; in the character-based estimate (≈4 chars/token), an estimated 21,678-token router + 31,710-token tool schemas = 53,388 tokens, which is 83.0 % of the reported 64,333 and ≈87 % of the estimated 61,633 decomposition (28,166 + 31,710 + 1,757). All router/tool token shares are labelled as estimates. 787k–846k appears only as qualified context.

### M6 — Wrong caption and wrong cross-reference
**Accepted.** The compact-router table row now reads "first-request total 60.0k→40.2k/38.1k estimated tokens (system prompt alone 28.1k→8.3k/6.2k)". The rollback cross-reference was changed from §6.4 to §6.7 (both occurrences); §6.4 is ablation.

### M7 — Three store sizes without provenance
**Accepted.** §3.2 now gives snapshot/scope for each figure: 11 Dec copy = 124,291 total / 19,167 active in the project namespace; 16 Dec owner-migration snapshot = 124,935 total / 19,222 in that namespace (0 tombstones there; +55 records vs 11 Dec); 17 Dec read-only count = 125,001 total, 19,222 base namespace, 3,393 merged owner namespace. The 19,222 base-namespace records are the pre-existing shared foundation; the 19,167 are active records on an earlier copy.

### M8 — Recall numbers without sample size/CI and with a causal claim
**Accepted (with an explicit limit).** §3.2 now states: evaluation on a copy of 11 Dec (124,291 records total; active 19,167); exact-question set n=30 for rank inspection; "engine reached 0.500" is an observation; attribution to the lexical index is marked as interpretation/hypothesis, not an isolated ablation result. The multi-view experiment is n=42 questions on 1,200 of 19,167 records; single window/mean/non-overlap controls are given; limit that absolute values are inflated is kept. Confidence intervals were not computed; the text labels the numbers as descriptive and small-sample. Causal language ("because the lexical path carried it") was removed. Muse cross-language numbers (10/10 vs 6/10) are attributed to Minka's report.

### M9 — Epistemic labels promised but not applied consistently
**Accepted.** The intro now says labels are used "where the distinction is load-bearing" and notes that §6 tables are measured [M], §8 separates supported/plausible/vision [P], and §4/§3 interpretations are [I]. Section 6 heading and key tables/subheads carry [M]; §7.2/§3 claims carry status; we did not attempt to bracket every sentence, matching the softer intro wording.

### M10 — "Quality equal" exceeds the evidence
**Accepted.** All "without quality change"/"quality stable"/"equal" strength phrases found were replaced by "no rubric-detected quality difference (rubric is a proxy; blind spot checks found grounding errors in every arm)" or equivalent. This applies to §6.1, §6.2, §8.3 and the Abstract. The blind sample limits (n=4/arm, ceiling, descriptive) are stated.

### M11 — Unexplained Phase 10a extended anomaly
**Accepted.** A dedicated paragraph in §6.7 reports the anomaly: D_full (with N3b) had lower first-prompt median (17,229 vs C 18,702) but higher total prompt median (74,074 vs 58,566) and tool-error mean (0.714 vs 0.643), n=14/arm. It states the mechanism is not isolated; the direction is consistent with remaining N3b behaviour (more subsequent calls/errors) and is an additional reason to exclude N3b, not evidence for it. No re-run was done; it remains a recorded anomaly.

### M12 — Reproducibility only with private archive
**Accepted.** §10/§11 rewritten: the private archive is not a publication asset; a separate **sanitized publication selection** accompanies the study (sanitized scripts, tasks/fixtures with a lab-root placeholder, selected aggregate/per-run JSON, no raw captures or credentials). "Reproducible" is qualified as reproducible-with-configuration; full rerun requires a Hermes lab profile, model/provider and the reader's own keys (not included). Appendix B now describes only safe verification from the selection (`sha256sum -c`, recomputing tables from summary JSON, inspecting tasks/rubrics); internal paths removed.

---

## Editorial recommendations R1–R8

- **R1 — title/abstract tone. Accepted.** The Abstract now states AOA is "not a replacement proposal" and "a collection of compatible hypotheses built on Hermes's existing tools, skills, hooks, memory providers and gateway." The requested title remains as instructed; the honest framing is explicit in the first abstract paragraphs.
- **R2 — §4 personal perspective. Partially accepted.** The full study retains the complete first-person §4 (the owner explicitly wants the personal perspective preserved in the main study). The compact contribution for Hermes issue #33002 condenses the personal note to one short paragraph and points to the full study for the full section. We agree with the underlying concern about anthropomorphism; the section keeps [I] labels and separates measurable corrections from interpretation.
- **R3 — German quotes. Accepted.** The German quotes ("belastbare Validierung", the migration message, the consolidation phrase) were translated/removed in the study.
- **R4 — tool-count drift. Accepted.** §2.2 has a tool-count note: 62 in the Phase-0 smoke capture, 61 in Phases 1/2, 48 in the isolated gateway, 14–21 visible lease tools; they reflect tool-set/profile-version and CLI-vs-gateway surfaces and are not one identical baseline. The §6.1 table label refers to this note.
- **R5 — `/ask` overselling. Accepted.** §6.5 and §8.1 distinguish deterministic `/status` (short tasks) from `/ask` (long tasks, 2–5 s answer, not free, no speed guarantee).
- **R6 — Phase-3 wall-time. Accepted.** §6.2 now states explicitly that selection is not generally faster: it trades wall time for tokens at 50k and 250k and adds calls.
- **R7 — blind means as precision. Accepted.** Blind results now show raw per-arm totals (n=4, ceiling 32) alongside descriptive means: 10b A 31/32 [7,8,8,8], C 30/32 [6,8,8,8], D 30/32 [7,7,8,8]; 10c A 29/32 [6,7,8,8], C 32/32 [8,8,8,8], D 30/32 [6,8,8,8]; explicit "descriptive only, n=4".
- **R8 — length. Partially accepted.** The full study is kept comprehensive because the brief requires the complete architecture vision, personal perspective, failed approaches, archive/review methodology and future proposal. A **compact GitHub Discussion draft** (separate document) is produced as the entry point, following the review's suggestion to lead with the problem, three findings, limits and a link. Hiding §2.4/§5 in appendices was not done; the Discussion solves the capacity concern without deleting the full record.

---

## Required additions from the brief and Minka's gaps

- **Related Work and what is ours.** New §2.5 lists known patterns (Agent Skills progressive disclosure, tool-search/deferred tools, RAG/context selection, MemGPT/Letta memory tiering, durable workflow supervisors/idempotency, capability-based security, CQRS-like deterministic read models) and separates them from our specific implementation/combination contributions (capability-lease lifecycle, memory-policy state machine, integrated measured runtime, negative results, review methodology). Not a systematic literature review; no priority claims.
- **Issue #441 Confidentiality Inheritance.** Added to §3.6 and §8.3 as a dated **post-freeze** report from Minka (reported confirmed 16 Dec by the issue owner; not independently reproduced here): the engine creates derived data (consolidation copies source text into new active records; `entities()`/profiles and `think()` triggers expose private text), and classification is lost at generation, not only at read. Every read path must be controlled **and** classification must be inherited at derivation.
- **Muse pull-only vs Hermes runtime hooks.** §3.4 now states: Muse has no pre-turn lifecycle hook; a memory policy that asks "recall needed?" can only be simulated via prompt rules there. Hermes's hook/middleware architecture is a precondition for implementing the policy and a strength relative to closed hosts.
- **Cross-Language Recall.** §3.2 adds Muse adapter results reported by Minka (same-language 10/10, cross-language 6/10 bundled embedder) and explicitly notes our lab fixtures did not test language mixing; open gap.
- **Conversation Ledger versus Facts / correction history.** §3.3 adds the consequence of `capture=user`: no assistant statements in memory → no verifiable correction history of the agent's own claims inside the memory layer; ledger-versus-facts is an open design question requiring provenance/retention policy.
- **Untested provider exchangeability.** §3.4, §8.1 principle 7 and §8.3 stage 7 state that only one memory provider has run through the adaptive policy; swapability is interface-level, not an empirically demonstrated property, and needs a second-provider run.
- **117 evaluated vs 3 gaps; per-phase cost effects; outlier treatment; M2/M3/M4/M11** — done as above.
- **Personal origin and collaboration.** The origin story, §4 first-person perspective, the Helper methodology (with the full correction table) and the new §5.1 on Minka's two reviews are preserved in the full study; the Discussion draft carries a short combined note.

## Answers to Minka's open questions (§7)

1. The Discussion lead is Stage 0/1 (low-cost, measurable), with the full architecture vision linked in the study/repository; the full study serves the architectural discussion. We accept the review-capacity argument for the entry point, not as a reason to weaken the full study.
2. Cache-aware list cost is shown in §6; a separate invoice-grade recalculation is not possible without plan/tariff data, and list_cost remains an estimate. The captured fields do distinguish cached reads and uncached input (M4).
3. The 10a extended anomaly is reported as measured and unexplained; the direction is consistent with remaining N3b but the mechanism is not isolated (M11).
4. Yes: §3.3 and the whole public study are redacted before any sharing; the private archive remains the only place with identifiers.
5. Yes: the Confidentiality Inheritance finding is included as a dated post-freeze note with its source and status, not silently inserted.

## Residual disagreements / boundaries

- **UID detail (decided):** the numeric service-account UID used in the Phase-8 boundary test is not a personal identifier; it was removed from the study prose in favour of "a separate service account", while the numeric measurement stays in the sanitized result JSON for reproducibility. It carries no name, path or personal data.

- We accept the cache-disclosure gap; we do not accept an attribution that the computation ignores cache reads (the captures show provider `list_cost` with separate `cache_read`; it is still not invoice-grade, M4). We do not attribute that stronger sub-claim to Minka's written point.
- We do not shorten or drop the personal perspective from the full study (R2/R8 partial): it is kept, clearly labelled [I], with a shorter Discussion version; the owner explicitly requested it remain.
- The 10a anomaly stays unexplained; no new experiment was run to force an explanation (research is frozen).
- The full raw archive is not published; a private archive is preserved unchanged and a sanitized selection is published instead.
