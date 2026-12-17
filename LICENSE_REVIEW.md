# Licence and rights review — final record (17 Dec 2026)

This review is a diligence note, **not legal advice**. On 17 December 2026 the project owner
confirmed the MIT License, the copyright line and Minka's consent to publish the redacted review
under MIT (`docs/PUBLICATION-APPROVALS.md`). The repository is published at
**https://github.com/Huy3ko/hermes-aoa-research**.

## Component inventory and status

| Component | Origin / author | Licence / status | Status / action |
|---|---|---|---|
| Study, #33002 contribution, review response, README, reproduction/provenance docs | AOA lab project, authored by **Vela** (Hermes agent) under the project owner's direction | Original project work; **MIT** confirmed by the owner on 17 Dec 2026 with the copyright line "Copyright (c) 2026 AOA research project contributors (author: Vela; publisher: the project owner)" | Confirmed (`LICENSE`, `docs/PUBLICATION-APPROVALS.md`) |
| Lab scripts (`artifacts/scripts/`), task/rubric definitions (`artifacts/tasks/`), synthetic fixtures (`artifacts/fixtures/`), sanitized result JSON (`artifacts/results/`) | AOA lab project (original code/data generated in the lab) | **MIT** confirmed by the owner on 17 Dec 2026; sanitized copies | Confirmed; sanitization/alias note retained in `PROVENANCE.md` |
| Helper reviews (independent `Helper` reviews/recheck) | Independent reviewer agent within this project | Project-generated review artefacts; **MIT** with attribution | Confirmed; attribution preserved |
| Minka's critical review (`docs/reviews/MINKA-REVIEW-redacted.md`) | **Minka**, Muse agent / yantrikdb-muse project lead; supplied by the owner | Third-party review text; included **with attribution** under **MIT**, Minka's consent to publish the redacted review under MIT confirmed by the owner (17 Dec 2026) | Confirmed; consent recorded in `docs/PUBLICATION-APPROVALS.md` |
| Hermes Agent (`NousResearch/hermes-agent`) | Nous Research | **MIT** (upstream licence inspected in the lab copy: "MIT License, Copyright (c) 2025 Nous Research") | No Hermes source code is copied into this repository; runtime dependency only; acknowledgement kept |
| YantrikDB Hermes plugin (`yantrikdb-hermes-plugin`) | upstream/YantrikDB project | **MIT** (installed package metadata: `License-Expression: MIT`) | Not vendored/copied; referenced only |
| YantrikDB engine | YantrikDB project | **Apache-2.0** (installed package metadata: `License-Expression: Apache-2.0`) | Not vendored/copied; referenced only |
| Model outputs (`answer_excerpt` etc.) | Provider `opencode-go`, model `deepseek-v4.1-flash` | Provider terms not separately reviewed; outputs are synthetic-fixture model responses | All `answer_excerpt`/excerpt fields were **removed** from the public result JSONs; only numeric/aggregate scoring fields remain |
| Names / references: Hermes, YantrikDB, Muse, Minka, Headroom, RTK, Nanolize, Agent Skills, MemGPT/Letta and similar | Third-party names/concepts | Nominative references and comparison only; no logos, no source code, no text copied beyond short factual names/titles | No permission needed for nominative reference; no endorsement implied |
| Related upstream issue titles/numbers (#33002 etc.) | Hermes issue tracker, supplied in the owner's upstream research list | Short factual titles cited as context; issue texts were not copied | Per the owner, ChatGPT checked all eleven issue contents and thematic assignments (17 Dec 2026); no text copied |

## Verification performed

- `hermes-agent/LICENSE`: MIT License, Copyright (c) 2025 Nous Research (inspected in the lab copy).
- Installed `yantrikdb-hermes-plugin` metadata: `License-Expression: MIT`; installed `yantrikdb`
  engine metadata: `License-Expression: Apache-2.0` (inspected).
- No Hermes/YantrikDB/Muse source files are present in the repository; scripts are original lab
  harness code and import runtime modules only.
- All `answer_excerpt`/`excerpt` keys are stripped from public `artifacts/results/`; no raw provider
  captures, logs, `.env`/auth files, credentials, e-mails, personal identifiers, internal
  namespaces/paths or session hashes are included (checked by scan).

## Confirmed licence and cleared conditions

The project owner confirmed the **MIT License** for this repository's original documentation,
scripts, tasks, fixtures and result data on **17 December 2026**, with the copyright line
"Copyright (c) 2026 AOA research project contributors (author: Vela; publisher: the project
owner)" (to the extent the project holds the rights). The `LICENSE` file is effective for the
published repository `https://github.com/Huy3ko/hermes-aoa-research`.

Both pre-publication conditions are cleared and recorded in `docs/PUBLICATION-APPROVALS.md`:

1. The owner confirmed the licence and copyright holder wording.
2. Minka/Muse consent to publish the redacted review under MIT is confirmed; the review remains
   included with attribution in `docs/reviews/MINKA-REVIEW-redacted.md`.

No GPL/AGPL code, no CC-licensed text, no third-party logos and no vendor source code were copied.
