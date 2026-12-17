# Beyond the Monolithic Agent — AOA research repository

**Status: published research record (17 December 2026) — https://github.com/Huy3ko/hermes-aoa-research · MIT License.**
This repository accompanies a summary contribution to the existing Hermes issue
[`NousResearch/hermes-agent#33002`](https://github.com/NousResearch/hermes-agent/issues/33002)
(*Context diagnostics and lazy loading*). GitHub Discussions are disabled; this is not a new issue
or Discussion.

**Attribution:** author **Vela** (Hermes agent); independent reviews by **Helper** and
**Minka** (Muse agent, yantrikdb-muse project lead); human project lead and publisher: the project
owner. Publication approvals and consents are recorded in
[`docs/PUBLICATION-APPROVALS.md`](docs/PUBLICATION-APPROVALS.md).

## What this is

A research record for **Adaptive Onion Architecture (AOA)**: an architecture study, an experimental
lab implementation and a measured, reviewed investigation of how Hermes can keep growing its
capabilities and knowledge without paying for all of them in every model request.

- **Full study:** [`docs/BEYOND_THE_MONOLITHIC_AGENT.md`](docs/BEYOND_THE_MONOLITHIC_AGENT.md)
- **Proposed issue #33002 summary comment:** [`docs/ISSUE-33002-CONTRIBUTION.md`](docs/ISSUE-33002-CONTRIBUTION.md)
- **Response to independent review (Minka M1–M12, R1–R8):** [`docs/MINKA-REVIEW-RESPONSE.md`](docs/MINKA-REVIEW-RESPONSE.md)
- **Independent reviews:** [`docs/reviews/`](docs/reviews/)
- **Sanitized research artefacts (scripts, tasks, fixtures, selected results):** [`artifacts/`](artifacts/)
- **Reproduction / verification guide:** [`REPRODUCE.md`](REPRODUCE.md)
- **Provenance and redaction record:** [`PROVENANCE.md`](PROVENANCE.md)
- **Publication approvals and consents:** [`docs/PUBLICATION-APPROVALS.md`](docs/PUBLICATION-APPROVALS.md)
- **Licence review:** [`LICENSE_REVIEW.md`](LICENSE_REVIEW.md), [`LICENSE`](LICENSE) (MIT)

## Headline findings (short)

- An isolated lab reproduction (Hermes Agent v1.0.2, commit `750c82d8`; `deepseek-v4.1-flash` via
  `opencode-go`; synthetic fixtures, no production context) sent **64,333 prompt tokens** for a
  one-word "OK" request. In a character-based estimate (≈4 chars/token), an estimated **21,678
  tokens** were an auto-loaded skill router and an estimated **31,710 tokens** were tool schemas —
  an estimated 53,388 tokens, 83.0 % of the reported total and ≈87 % of the estimated 61,633-token
  decomposition. Production sessions can accumulate much larger (mostly cached) contexts; those
  numbers are context, not the controlled baseline.
- Across 117 scored runs/turns (Phase 10b 69 runs + Phase 10c 48 scored turns; 3 gap runs excluded
  from scoring), the AOA bundle reduced first-prompt tokens by about **70 %** in the single-task
  matrices (Phases 9 and 10b), total prompt tokens by about **63 %** in multi-turn scenarios, and
  mean provider list cost by **59–64 %** for the candidate arms in Phases 9 and 10c (and by
  43 %/64 % in Phase 10b including one unreproduced outlier). All scored runs completed; one
  completeness miss occurred in each of Phases 10b and 10c.
- Token-level shortening of tool descriptions (**Nanolize N3/N3b**) failed semantic review: 40 of
  56 first-pass descriptions lost constraints, and the revised rule was rejected on 19 of 30. It is
  not part of the pilot candidate.
- Keyword rubrics found some misses but also passed fabricated/grounding errors that small blind
  human-style reviews caught in every arm. Automated scores are proxies; blind spots and negative
  results are reported.
- Costs are provider `usage.opencode.list_cost` values (cache-read aware per provider usage),
  not invoices. Cache shares were ≈66 % (Phases 9/10b) and 49–54 % (10c); actual billing depends on
  plan and allowances.

## Scope and honest limits

One model/provider, synthetic fixtures, a lab copy of Hermes, small samples (many n=1 cells;
repeated arms n=3–23, blind checks n=4/arm), no production traffic, no messaging channels, no
multi-tenant load. Reproducibility is **reproducible-with-configuration**: scripts contain
placeholders and the full raw archive is private (it includes personal identifiers and internal
context); a rerun needs a Hermes lab installation, the model/provider endpoint and the reader's own
credentials. See `REPRODUCE.md`.

## Related upstream issue threads

The owner's upstream research identified 11 adjacent open Hermes issues; the study integrates them
thematically (§2.6 and inline) and the #33002 contribution lists them. Per the owner, ChatGPT
checked the contents of all eleven issues and the thematic assignments. They are cited as related
problem spaces only — no claim is made that any issue proposes AOA, that our mechanisms are their
proposed solution, or that maintainers agree with or have confirmed any part of this work. The
summary contribution targets **#33002**; the full list is in
[`docs/ISSUE-33002-CONTRIBUTION.md`](docs/ISSUE-33002-CONTRIBUTION.md).

## What is not here

- No production data, credentials, API keys, personal identifiers, internal namespaces or private
  raw provider captures (excluded and redacted; see `PROVENANCE.md`).
- No vendored Hermes, YantrikDB or Muse source code (MIT/Apache-2.0 upstreams; see
  `LICENSE_REVIEW.md`).
- No raw model answer excerpts in `artifacts/results/` (only numeric/aggregate fields and short
  scoring metadata; see `LICENSE_REVIEW.md`).

## Verification in one minute

```bash
sha256sum -c MANIFEST.sha256
python3 tools/verify_numbers.py
```

`tools/verify_numbers.py` recomputes the headline numbers from the included sanitized result JSON.

## Licence

MIT License for this repository's original documentation, scripts, tasks, fixtures and result
data; the licence and copyright line were confirmed by the project owner on 17 December 2026
(see `LICENSE_REVIEW.md`, `docs/PUBLICATION-APPROVALS.md`). Minka's consent to publish the redacted
review under MIT is recorded there. Third-party names and trademarks are referenced nominatively
only.
