# Reproduction and verification guide

This is a sanitized, publication-suitable selection of research artefacts, not a turnkey replay of
the private lab. This guide separates (A) what anyone can verify from this repository, (B) what a
rerun requires, and (C) how the measurements were made.

## A. Verify without credentials (works on this repository alone)

Requirements: Python ≥ 3.11 (standard library only), `sha256sum`.

```bash
# 1. Integrity of every file in this repository
sha256sum -c MANIFEST.sha256

# 2. Recompute the headline figures from included sanitized result JSON
python3 tools/verify_numbers.py
```

`tools/verify_numbers.py` reads `artifacts/results/` (selected phase summaries, per-run result
JSON, blind summaries) and prints the key figures referenced in the study:
64,333 / 64,535 lab prompts, 69 + 48 scored units (3 gap turns excluded), 117 scored runs/turns,
Phase 9/10b/10c cost means and reductions, cached shares, blind raw totals, and the C_full outlier
and its exclusion. It does not touch the network or any private archive.

Inspect raw (synthetic) definitions directly:
- tasks and rubrics: `artifacts/tasks/` (JSON; absolute lab paths are `<AOA_LAB_ROOT>` placeholders);
- fixtures: `artifacts/fixtures/` (plain synthetic text);
- scripts: `artifacts/scripts/` (path placeholders; see C);
- selected per-run and aggregate results: `artifacts/results/` (JSON only; no provider request bodies
  or stdout/log transcripts, and no model answer excerpts — see `PROVENANCE.md`/`LICENSE_REVIEW.md`).

Sanitization note: docs and artefacts are sanitized copies. Internal names/IDs/paths and aliases
(e.g. reviewer/helper names) are replaced by placeholders or generic labels; therefore some file
texts differ from the private originals, and `MANIFEST.sha256` hashes the sanitized files here, not
the private archive.

## B. What a full rerun requires (not included)

The measurements were made in an isolated Hermes lab profile on one host. To rerun a phase you need:

- a Hermes Agent installation matching the lab baseline (v1.0.2, commit `750c82d8`) and the lab
  profile configuration (SOUL/router/plugins/memory provider; the profile itself is not shipped);
- a model/provider endpoint: `deepseek-v4.1-flash` via `opencode-go` (or another endpoint/your own
  credentials); credentials are intentionally not included;
- a per-run sandbox (`systemd-run --user` with `PrivateNetwork`, read-only system, private tmp/work)
  and a local capture proxy recording usage per request;
- the frozen pre-experiment snapshot and test fixtures; scripts in `artifacts/scripts/` contain
  literal `<AOA_LAB_ROOT>` placeholders where absolute lab paths were removed. Replace them with
  your lab checkout path/configuration before attempting a run (and treat scripts as reference
  implementations of the method, not as a packaged runner).

Expected differences on rerun: model sampling varies; timings and list costs vary with provider
pricing/plan/cache state; some phases used one model/provider only. The report distinguishes means,
medians, outliers and sample sizes; the C_full outlier in Phase 10b was not reproducible in two
additional runs. No phase warranted a production run — all data is synthetic.

## C. How the measurements were made (map to the study)

| Phase | What ran | Key files here | Key result fields |
|---|---|---|---|
| 0–2 | baseline prompt breakdown; compact/hidden-index/deferred/lease variants | `artifacts/results/phase0`, `phase1*`, `phase2*` | `summary.json`, `results.json` |
| 3–4 | request-local context selection; adaptive memory policy/probe | `phase3*`, `phase4*` | `results.json`, probe JSON |
| 5–6 | delegation and typed handoff; ablation/consolidation | `phase5*`, `phase6*` | `results.json`, `*summary*.json` |
| 7–8 | interaction core, worker faults, budgets, security boundaries, LLM `/ask` | `phase7*`, `phase8*` | summaries/results |
| 9 | Nanolize four-way matrix | `phase9*` | summary/results/extra |
| 10a | tool-description semantic review, rubric correction/rescore, extended matrix and ablation | `phase10a*` | `phase10a-summary.json`, `phase10a-rescore*.json`, `n3_review` under `artifacts/results/` |
| 10b | 69-run validation, blind review, rollback drill, outlier/rechecks | `phase10b*` | `phase10b-summary.json`, `phase10b-blind-summary.json`, `phase10b-rollback.json` |
| 10c | 51 turns (48 scored + 3 gap) multi-turn, gateway rollback with `/v1/runs` task, second blind review | `phase10c*` | `phase10c-summary.json`, `phase10c-blind-summary.json`, `phase10c-resume-check.json`, `phase10c-gateway-rollback.json` |

Cost formula: sum of provider `usage.opencode.list_cost` over every model call in a run (not
`prompt_tokens × list price`). The captures expose separate `input` (uncached), `output`,
`reasoning`, `cache_read`, `cache_write_5m`, `cache_write_1h`. Billed amounts can differ by plan and
allowance; treat all cost figures as comparative list estimates.

## D. What cannot be reproduced from this repository

- Provider-level private captures and raw tool/stdout transcripts are in the private archive and not
  published.
- The full lab profile (including personal/internal configuration and credentials) is not included.
- Production integrations, messaging/desktop channels, long-session pruning under pressure,
  cross-language recall, a second memory provider through the same policy, and a production gateway
  restart were not tested.

More detail, negative results and correction history are in
[`docs/BEYOND_THE_MONOLITHIC_AGENT.md`](docs/BEYOND_THE_MONOLITHIC_AGENT.md),
[`docs/MINKA-REVIEW-RESPONSE.md`](docs/MINKA-REVIEW-RESPONSE.md) and
[`docs/reviews/`](docs/reviews/).
