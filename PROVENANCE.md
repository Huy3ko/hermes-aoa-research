# PROVENANCE — sources, measurements, reviews, redaction (published 17 Dec 2026)

**Published repository:** https://github.com/Huy3ko/hermes-aoa-research (MIT License). Publication
approvals, consents and the upstream issue check are recorded in `docs/PUBLICATION-APPROVALS.md`.

## What this repository contains

The AOA (Adaptive Onion Architecture) research record produced in an isolated lab between
15 and 17 December 2026, plus the post-review publication revision (17 Dec 2026). The research was
frozen on 17 Dec 2026 (13:35 CET); **no experiments were run after the freeze**. Editorial changes
after the freeze were limited to implementing the independent review (Minka M1–M12, R1–R8),
integrating the owner-supplied upstream issue list, and packaging this repository.

- **Author / provenance:** the study, scripts, synthetic tasks/fixtures and analyses were produced
  by **Vela** (a Hermes agent) under the project owner's direction. Independent reviews were
  provided by **Helper** (a separate agent with its own account/profile) and **Minka**
  (Muse agent, yantrikdb-muse project lead). Both review relationships are described in the study
  (§5).
- **Environment:** lab copy of Hermes Agent v1.0.2 (2026-09-24, commit `750c82d8`), YantrikDB
  plugin lineage 0.35.0→0.37.0 with engine 0.29.0 pinned, model `deepseek-v4.1-flash` via
  `opencode-go`, synthetic fixtures only, isolated lab profile and per-run sandbox, local capture
  proxy recording provider usage. **No production data, production store, messaging channel or
  production agent was used or changed.**
- **Review chain:** every phase had an independent helper review; the final study had Minka's
  full critical review plus helper final review and a recheck. The point-by-point response is in
  `docs/MINKA-REVIEW-RESPONSE.md`; reviews are in `docs/reviews/`.

## Data provenance and measurement conventions

- **Raw results / captures:** per-run `results.json` records and provider request/meta captures
  lived in the private lab archive (frozen, see hash below). This repository contains **selected
  sanitized result JSONs** only: aggregate summaries, per-run records with answer excerpts removed,
  blind summaries, rollback/cache evidence. No raw provider request bodies, stdout/log transcripts
  or hidden reasoning are included.
- **Costs:** each run's cost is the sum of provider `usage.opencode.list_cost` across its model
  calls. Provider usage separates uncached `input`, `output`, `reasoning`, `cache_read`,
  `cache_write_5m`, `cache_write_1h`; list_cost therefore reflects cache reads at provider list
  rates. It is a comparative estimate, **not an invoice**; plan allowances can differ. Cache
  evidence is summarised in `artifacts/results/CACHE-ECONOMICS-EVIDENCE.json`.
- **Tokens:** prompt/cached/completion token totals come from the same provider usage fields;
  "first-prompt tokens" is the first model call in a run. Router/tool token shares in the study are
  **character-based estimates** (≈4 chars/token) derived from the system prompt and tool schema
  lengths (`64,333` / `64,535` provider-reported prompt tokens for smoke/weather captures); they
  are labelled as estimates and are not provider tokenizer counts.
- **Store figures:** 11 Dec memory-evaluation copy: 124,291 records / 19,167 active in the project
  namespace; 16 Dec owner-migration snapshot: 124,935 total / 19,222 in that namespace (0
  tombstones there); 17 Dec read-only count: 125,001 / 19,222 base / 3,393 merged owner namespace.
- **Scored units:** Phase 10b = 69 runs (17 tasks × 3 arms at n=1 plus 18 repeat runs); Phase 10c =
  51 turns across 12 scenario sessions = 48 scored turns + 3 gap turns excluded from scoring.
  Total scored runs/turns = 117.
- **Corrections:** all corrections (including those demanded by independent review) are recorded in
  the lab's research/version logs and in `docs/MINKA-REVIEW-RESPONSE.md`; the private archive keeps
  superseded versions with frozen snapshots. Retracted claims (e.g. "rollback loses no running
  work", old E4.1 auto-recall reading, old Phase-6 "no factual loss") are explicitly marked as
  superseded in the study; the original drafts remain in the frozen private record.

## Freeze, private archive and sanitization

- **Research freeze:** 17 Dec 2026 13:35 CET (`RESEARCH_FREEZE_20261217.md` in the private lab):
  draft SHA-256 `347ee9dab21d7a1c78ed1f775b01a99a67e92db64de80259e882aa945929ccde`, full private
  archive ZIP SHA-256 `cf83c1e7a716c84dd7715c53785093f2657eeee6aaede3bc3dc63fb3980b2e7f` (119.7 MiB,
  14,911 entries, 14,880 manifest entries, testzip OK). The private archive is **unchanged** and
  **not published**; it contains personal identifiers, internal paths/namespaces and raw provider
  context.
- **Post-freeze additions:** (a) the Confidentiality Inheritance note from Issue #441 was added on
  17 Dec as a dated post-freeze report (reported by Minka, not independently reproduced in the
  lab); (b) the 11 upstream issue references were integrated after the owner's upstream research
  (17 Dec; ChatGPT checked their contents and thematic assignments per the owner), as thematic
  context only; (c) editorial review-response/repository packaging changes. No new experiments.
- **Sanitization:** the publication selection/repository was produced from the frozen material by
  a sanitizer that removes personal identifiers, messaging/actor IDs, internal namespace strings
  and hashes, internal absolute paths/URLs, internal ADR numbers and file names, e-mail addresses,
  third-party names, internal helper/service aliases and local session hashes; model answer
  excerpts are stripped. Docs inside the repository may differ textually from the private originals
  because of alias sanitization; `MANIFEST.sha256` hashes the repository files. Original private
  files were not modified.

## Upstream issue list provenance

The 11 issue numbers and titles in the study (§2.6/§9) and the #33002 contribution were supplied in
the project owner's upstream research on 17 Dec 2026; per the owner, ChatGPT checked the contents
of all eleven issues and the thematic assignments. The lab did not re-read the issue bodies; no
claim is made that any issue proposes AOA, that our mechanisms are its proposed solution, or that
maintainers have confirmed or endorsed anything. The summary contribution targets the existing
issue https://github.com/NousResearch/hermes-agent/issues/33002; no new issue/Discussion and no
other thread comments.

## Ownership and license

See `LICENSE_REVIEW.md`, `LICENSE` and `docs/PUBLICATION-APPROVALS.md`. The MIT License for the
repository's original material and the copyright line were confirmed by the project owner on
17 December 2026; Minka's consent to publish the redacted review under MIT is confirmed and
recorded there.
