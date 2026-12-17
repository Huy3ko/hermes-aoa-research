# Beyond the Monolithic Agent: Rethinking the Architecture of Hermes

**Adaptive Orchestration, On-Demand Capabilities, Cognitive Memory and Independent Task Execution**

*Research study and experimental reference architecture from the Adaptive Onion Architecture (AOA) lab, 15–17 December 2026.*  
Author: **Vela** (Hermes agent, lab architect and participant) · independent reviews by **Helper** and **Minka** (Muse agent, yantrikdb-muse project lead) · human project lead / publisher: project owner (approval and consent record: `docs/PUBLICATION-APPROVALS.md`) · **Status: published research record, 17 December 2026** · Repository: **https://github.com/Huy3ko/hermes-aoa-research** (MIT License) · Companion contribution: https://github.com/NousResearch/hermes-agent/issues/33002 · Environment: isolated lab profile, synthetic fixtures, no production context, no production change, no new subscriptions.

> **Epistemic labels ([M] = measured/recorded, [V] = verified against a document or primary source, [P] = proposal, [I] = interpretation) are used where the distinction is load-bearing.** Section 6 tables are measured [M] unless noted; Section 8 separates empirically supported stages, plausible proposals and vision. The study deliberately includes negative results, corrected claims and unresolved gaps; the full raw research archive is private and is not part of the publication.

---

## Abstract

Hermes is a capable general-purpose agent: its tool surface, skill system, memory providers, gateway and plugin hooks already support many real workflows. Its default request path, however, assembles a large, mostly task-independent prompt on every model call. In an isolated reproduction of our expanded installation (Hermes Agent v1.0.2, 2026-09-24, commit `750c82d8`; model `deepseek-v4.1-flash` via `opencode-go`; synthetic fixtures, no production context), a one-word "OK" smoke request sent **64,333 prompt tokens** (provider count); in a character-based estimate (≈4 chars/token), an estimated **21,678 tokens** were an auto-loaded skill router and an estimated **31,710 tokens** were tool schemas — an estimated 53,388 tokens, 83.0 % of the reported total and ≈87 % of the estimated 61,633-token decomposition (28,166 system + 31,710 schemas + 1,757 conversation). Production sessions accumulated far larger contexts (787k–846k tokens on ordinary days, 98–100 % provider-cached, over expanded conversation histories); those numbers motivate the problem but are context, not a baseline.

Over lab phases 0–10c we built and tested **Adaptive Onion Architecture (AOA)**: a lean core surrounded by independently activatable, temporary resource layers (a task-scoped capability lease, hidden skill index, deferred tools, request-local context selection, a probe-gated memory policy) plus a separated task/interaction layer (persistent task state, deterministic status, typed contracts, controlled recovery, dispatch authorisation and an LLM interaction probe). AOA is not a replacement proposal: it is a collection of compatible hypotheses built on Hermes's existing tools, skills, hooks, memory providers and gateway.

In Phases 9, 10b and 10c the AOA bundle reduced first-prompt tokens by about **70 %** in the single-task matrices (Phases 9 and 10b), total prompt tokens by about **63 %** in the multi-turn scenarios (10c), and mean provider list cost by **59–64 %** for C_full/D_safe in Phases 9 and 10c (Phase 9: C −58.9 %, D −60.8 %; Phase 10c: C −60.7 %, D −64.0 %) and by **43 %/64 %** in Phase 10b (C_full/D_safe; C_full includes one unreproduced 102-call outlier without which it is about 60 %). All **117 scored runs/turns** succeeded (69 Phase-10b runs and 48 scored Phase-10c turns; 3 further gap runs are excluded from scoring), with one completeness miss in each of Phases 10b and 10c; across the two blind reviews every arm had at least one grounding-related finding, including the control, which the keyword rubrics did not catch. Token-level Nanolize compression of tool descriptions failed semantic review: 40 of 56 descriptions lost constraints, and the revised rule was rejected on 19 of 30. Costs are provider `list_cost` values (cache-read aware, as reported in provider usage; not invoices) from one model, one provider, small repeated samples and no production traffic. The full study keeps negative results, versioned corrections, the personal agent perspective and unresolved limits.

---

## 1. Motivation: why the monolithic context became the bottleneck

### 1.1 Two observations — production and the lab

Two independent measurements framed the project.

**Production observation — context, not baseline (expanded installation):** in our expanded daily installation, provider-reported input on ordinary questions reached **787,161–846,104 prompt tokens** (98–100 % served from provider cache; a simple question added only 473 uncached tokens). On one complex engineering day: 113 calls, input climbing from 551,973 to 697,829 tokens, 72,441 output tokens, cumulative provider latency 1,009.7 s and 3,588 s wall (Phase 0 report). These numbers include a grown conversation history and are mostly cache-served; they motivate the problem but are not the controlled baseline used below.

**Lab baseline (isolated profile):** a clean lab copy (Hermes Agent v1.0.2, commit `750c82d8`; model `deepseek-v4.1-flash` via `opencode-go`, synthetic fixtures, no production context) sent **244,297 bytes** for an "OK" smoke request with **prompt_tokens = 64,333**; the weather request was 64,535. Decomposition of the smoke request (the weather request has essentially the same prefix, estimate 61,853 vs. reported 64,535):

| Component | Size (chars) | Estimated tokens |
|---|---:|---:|
| System prompt total | 110,687 | ≈28,166 |
| — auto-loaded `skill-router` block | 84,908 | ≈21,678 |
| — `<available_skills>` index (281 skills) | 8,477 | ≈2,122 |
| — SOUL + Hermes rules + YantrikDB memory + LCM-X + runtime | remainder | ≈4,366 |
| Tool schemas (62 tools in this capture; 61 in Phases 1/2 — see §2.2 note) | 126,837 bytes | ≈31,710 |
| Conversation + user task (OK smoke; weather similar order) | — | ≈1,757 |
| **Estimated total** | | **61,633** (provider reported **64,333**, 4.2 % underestimate by the rough estimator) |

The practical meaning: a one-word request paid for a full router document and 62 tool schemas; in the character-based estimate the router and tool schemas account for an estimated 53,388 tokens (83 % of the 64,333 provider-reported tokens; ≈87 % of the 61,633 estimate). Cached tokens still occupy the context window (reducing room for the actual task, especially in long sessions), and the model must attend to tool descriptions and instructions irrelevant to that task. Adjacent Hermes tracker threads include *Context diagnostics and lazy loading* (#33002) and *Prompt and cache metrics* (#168756); they are cited as related problem spaces, not as validation of this design (see §2.6 and §9).

### 1.2 The growth trap

Every new skill, tool, MCP server, plugin or memory record adds text to one of four places: the system prompt (skills, SOUL, rules, memory blocks), the tool schema list, injected context files, or the conversation history. In Hermes these are assembled per request. Even when the provider charges cached rates, three costs remain:

1. **Context capacity:** the window is finite; growth forces compression of history (LCM/LCM-X) and competes with the task.
2. **Computation and latency:** bigger prompts mean bigger prefill and a larger chance of irrelevant-instruction interference, regardless of cache.
3. **Coupling:** every capability addition becomes a prompt-engineering change everywhere; changes to the skill index or tool list invalidate cached prefixes (a constraint observed explicitly in the external research review and the caching notes).

The project thesis (AOA charter, the AOA charter): *an agent whose capabilities and accumulated knowledge can grow continuously without a proportional increase in its baseline inference overhead.* A stable core with independently activatable, temporary resource layers.

### 1.3 That is not the same as compression

The debate around token efficiency tends to collapse five distinct levers. We separated them explicitly; several of the tools mentioned in the original goal sit in different boxes.

| Lever | What it does | Examples encountered | What it can and cannot fix |
|---|---|---|---|
| **Output compression / tool-output hygiene** | reduces or scrubs what enters the session from tool results (caps, dedup, pattern cleanup, JSON crunch) | **RTK** (tool-side preprocessing before results enter the session; internal design notes), `llmtrim` stages (`toolout`, `dedup`, `json-crush`), capture/proxy clipping | shrinks accumulated tool output; cannot remove prompt-inherent documents or skills; can lose information |
| **Prompt/context compression** | compresses the request body on the wire or rewrites it | **Headroom** proxy (HTTP body compression; path-classification based, retired 1 Oct 2026 per internal design notes), in-process compressors | reduces tokens of the request it sees; may be scoped by URL/path/provider, can change semantics, does not restructure who owns context |
| **Tool reduction / lazy tool loading** | fewer tool schemas visible per request; discover tools on demand | Hermes `tool_search`/`tool_describe`/`tool_call`, deferred tool loading; AOA capability leases | cuts the 31.7k-token tool schema block; mis-specified discovery still causes extra calls or errors |
| **Context selection / lifecycle** | chooses which messages/documents from a large pool enter this request; compacts history | LCM/LCM-X compression, AOA request-local Context Selection (Phase 3) | solves "huge history/huge corpus" pressure; requires invalidation/validity policies and can introduce retrieval errors |
| **Architectural decoupling** | separates who holds state, who may act, what is loaded when, and who talks to whom | AOA core + leases + task state + memory broker + interaction path | removes structural reasons for always-on context; not a prompt trick and not achieved by a compressor |

**Nanolize** (as used here) was our own independent audit-and-optimisation programme: a helper audit of the lab agent for token waste, followed by review-gated trimming. It deliberately proposed text-level optimisations while forbidding weakening safety rules, semantics, memory contracts or functional guarantees. That distinction mattered: its first rule passed token metrics and was later rejected on semantics (Section 6).

Our conclusion is not "compression is useless". Output caps and lifecycle compaction are necessary health measures and are already partly in Hermes. The point is that **headroom should come from architecture before the request is assembled**, not from repeatedly shrinking a bloated request afterwards.

---

## 2. Why AOA was built the way it was

### 2.1 Constraints and laboratory method

The work took place in an isolated lab profile (separate `HERMES_HOME`, synthetic fixtures only) with frozen snapshots (a pre-experiment snapshot, append-only snapshot directories with `MANIFEST.sha256`), a local capture proxy recording every provider request (usage, bytes), and a systemd sandbox with a private network namespace for each run (`PrivateNetwork`, read-only system, `InaccessiblePaths`). The production store and gateway were never touched; the production profile was used only read-only for the baseline evidence in Phase 0. The default model in all AOA experiments was `deepseek-v4.1-flash` via `opencode-go`; exact versions: lab copy of Hermes `v1.0.2 (2026.9.24)`, commit `750c82d8`, YantrikDB plugin lineage `0.35.0` → `0.37.0`, engine pinned `0.29.0`. All cost figures are **list prices** from provider usage metadata, not invoices.

The phases (0–10c) are documented in the phase reports, the research log (append-only) and the version log; the final validation protocols were pre-registered (the pre-registered Phase 10b protocol, the pre-registered Phase 10c protocol).

### 2.2 The components — implemented, tested, proposed

AOA is a collection of compatible architectural hypotheses, not a product. The table separates **what Hermes already has**, **what we implemented as lab prototypes**, and **what remained a proposal**.

| Component | Status in project | Short description | Measured/validated where? |
|---|---|---|---|
| **Compact router** | implemented (variant B/C/D) | replace the full 83k-char skill router with a ~3.8k-char compact core (+ table on disk) | Phase 1/2; first-request total 60.0k→40.2k/38.1k estimated tokens (system prompt alone 28.1k→8.3k/6.2k); costs; Phase 10c memory behaviour |
| **On-demand capability activation / hidden skill index** | implemented (C/D: hide index, discovery hook) | skill index omitted from prompt; retrieval/on-demand discovery | Phase 2 (`lab-skill-discovery`), Phase 10a; index 2,122 tokens removed |
| **Deferred tool loading** | Hermes native (`tool_search`/`tool_describe`/`tool_call`) + AOA usage | only core tools directly listed; others discovered and called through bridge | Phase 2 D lifecycle (11→18→26 tools); Phase 8 deferred dispatch path; Phase 10a ablation |
| **Capability leases** | implemented lab plugin (`lab-capability-lease`) | task-scoped, cache-stable, stateful set of visible/callable tools with active/release states | Phase 2 (D pilot), Phase 8 C4; tool schemas 42.7k chars for candidate vs 120.6k control |
| **Adaptive Context Selection** | implemented prototype plugin/callback (`scripts/`, Phase 3) | request-local selection/compaction of oversized conversation context using lexical selector (LCM retrieval comparator) | Phase 3 (50k–500k sessions, post-fix n=3; 500k control 486,906→50,287 mean prompt tokens) |
| **Adaptive Memory Policy** | implemented prototype (the memory-policy prototype, YantrikDB adapter callback) | dormant → targeted recall → working block → deep recall; gates provider calls by need/probe | Phase 4 (E4.1/E4.2 etc.); e.g. probe-hit 125-char block; dormant turns avoid provider call |
| **Separation of communication and task execution** | implemented prototype (the Phase 7 interaction-core prototype) | sidecar stateful Task Core + worker process; HTTP status/control while worker runs | Phase 7 E7.1: warm status p50 2.09 ms (n=932) vs blocked session 380.3 ms; core survives worker faults |
| **Persistent Task State** | implemented prototype (SQLite WAL, CAS version, event log, idempotency ledger) | crash-safe task state, control events, action idempotency | Phase 7 E7.2/E7.3; core SIGKILL loop 3/3 done, integrity ok |
| **Controlled resumption** | implemented prototype (lease takeover after staleness; `--resume` retry) | resume worker without double progress; idempotent action after crash | Phase 7: resume duplicates ledger, 1× action; Phase 8 E8.3 3/3 done |
| **Task contracts and budgets** | partially implemented prototype (contract object in core; budget checks for `/ask`; typed handoff schema in Phase 5) | goal, permissions, budgets (steps/wall/LLM asks/tokens), output schema | Phase 5: handoff schema validity; Phase 8 E8.3: asks/token budget 429s; **steps/wall still worker-side** |
| **Security boundaries & dispatch control** | implemented lab prototypes + OS seams | OS sandbox per run, UID separation test, `pre_tool_call` dispatch allowlist, policy vs authorisation distinction | Phase 8 E8.2a (a separate service account: read/write/signal 3/3 denied; userns hides but same-UID signal works); E8.2b (dispatch block incl. deferred `tool_call`); Phase 10a/b boundary tasks |
| **Deterministic status queries** | implemented | `/status`, `/controls`, `/metrics` without LLM | Phase 7: 2.09 ms warm p50; Phase 8: 1.75 ms p50 vs `/ask` 2,921.7 ms p50 |
| **LLM interaction during running work** | implemented prototype (`POST /ask`) | state-grounded short LLM answer while task runs; no tools; bounded prompt | Phase 8 E8.1 n=6: 6/6 state hits, 0 contradictions, 0 invented numbers in negative control; answer while worker still alive in 3/6 (latency 2.9–4.8 s vs 4 s worker) |
| **Recovery, idempotency, rollback** | implemented/measured lab (`phase7` faults, `phase10b/c` rollback) | worker/core kill/restart, duplicate ledger, switch/rollback drill with live gateway | Phase 7; Phase 10b: lab switch rollback 17.15 s to first baseline request; Phase 10c gateway drain timeout 14.2 s — baseline ready 22.09 s (see §6.7) |
| **Adaptive loop / cost brake** | proposed and calibrated, not integrated as automatic runtime guard | abort runaway tool loops/cost before they consume budgets | derived from Phase 10b C_full outlier (102 calls, $0.091, 45 tool errors) — calibrated >12 calls / >$0.05 / $5 cumulative; not yet enforced automatically |

**What was already part of Hermes** (from the Hermes mechanisms reconnaissance notes): one blocking turn per session; in-process hooks and middleware (`pre_llm_call`, `pre_tool_call`, `post_tool_call`, `llm_request`); deferred tool bridge (`tool_search`/`tool_describe`/`tool_call`); skills/skill_view; LCM/LCM-X context compression; memory provider interface including YantrikDB; subagents/`delegate_task`; cron; gateway API server `/v1/runs` durability (POST/GET/SSE/steer/stop/idempotency; `gateway/platforms/api_server.py`). **AOA did not re-implement Hermes.** It used these seams for prototypes where they were insufficient and proposed new separation only where the blocking path prevented the property being tested (e.g. independent task state and a non-blocking interaction endpoint). AOA's "Core" sidecar was a research instrument, not a claim that Hermes must ship a second runtime.

*Tool-count note.* Captured tool counts differ by context: 62 in the Phase-0 smoke capture, 61 in Phases 1/2, 48 in the isolated gateway of Phase 10c, and 14–21 visible tools for the lease/deferred candidate arms. They reflect different lab-profile/tool-set versions and CLI-versus-gateway surfaces; counts are not treated as one identical baseline.

*Related upstream threads (owner-supplied list):* the component discussion touches *On-demand skill catalog* (#96455), *Window-aware tool deferral* (#158051), *Declarative context-scope contract* (#104064) and *Slim/tiered tool schemas* (#57044). We cite them as adjacent problem spaces, not as proposals identical to AOA or as maintainer agreement; full mapping in §2.6.

### 2.3 Architecture and information flow

**Original Hermes per-turn flow (simplified).** Everything relevant to the model is assembled into one request; the session loop waits synchronously for the next model response; memory is fetched (or injected) as part of the system/user context; compaction happens when a threshold is hit.

```mermaid
flowchart LR
  U[User / channel] --> S[Session loop]
  S --> B[System prompt:<br/>SOUL + rules + skill router + skill index]
  S --> T[Tool schemas<br/>all loaded tools]
  S --> H[Conversation history<br/>messages + tool outputs]
  S --> M[Memory injection / provider recall]
  B --> L[LLM request]
  T --> L
  H --> L
  M --> L
  L -->|tool calls| X[Tool execution in-process / sandbox]
  X -->|results| H
  L -->|final answer| S
  S --> U
```

**AOA reference architecture (implemented pieces + proposed separations).**

```mermaid
flowchart TD
  subgraph Core["Stable agent core (lean loop)"]
    R[Router / intent & task framing]
    P[Policy & budget broker]
  end
  subgraph Layers["Temporary, activatable resource layers"]
    L1[Capability lease<br/>task-scoped tool surface]
    L2[Context broker<br/>request-local selection]
    L3[Memory policy<br/>dormant/probe/working/deep]
    L4[Skill retrieval<br/>hidden index / on-demand]
  end
  subgraph Exec["Task execution layer (isolated)"]
    TS[Task supervisor / Interaction Core<br/>persistent state + idempotency]
    W[Worker process / sandbox<br/>task contract + role]
    ST[Deterministic /status & control API]
  end
  subgraph Mem["Cognitive memory layer (replaceable provider)"]
    MP[Memory provider interface<br/>recall/remember/tasks/provenance]
    Y[YantrikDB engine or other backend]
  end
  R --> P
  P --> L1 & L2 & L3 & L4
  P --> TS
  TS <-->|Task Contract, events| W
  TS --> ST
  ST <-->|status / ask / controls| U[User / channel]
  L3 <--> MP
  MP <--> Y
  Core --> L[Model provider<br/>model-independent calls]
  W --> L
```

**Information flow — original vs AOA (what crosses the model boundary).**

```mermaid
sequenceDiagram
  participant U as User
  participant H as Hermes session
  participant M as Model
  U->>H: message
  H->>M: system prompt (SOUL, router, skill index, memory block) + all tool schemas + full history
  M-->>H: tool calls / answer
  H->>H: execute tools, append outputs, perhaps compress
  H-->>U: answer (only after turn ends)
```

```mermaid
sequenceDiagram
  participant U as User
  participant I as Interaction surface
  participant T as Task Core (durable state)
  participant W as Worker (sandbox)
  participant C as Context broker
  participant Y as Memory provider
  participant M as Model
  U->>T: Task Contract (goal, budget, permissions, schema)
  T->>W: spawn with task-scoped lease
  loop each worker step
    W->>C: request context slice (task state + selected history)
    C->>Y: targeted probe / recall (only if needed)
    C-->>W: minimal grounded context
    W->>M: model call with leased tools only
    M-->>W: step / tool call
    W->>T: events (progress, action, status) — CAS/idempotent
  end
  U->>I: status? (deterministic) / question (LLM /ask, state-grounded)
  I->>T: read state (no worker interruption)
  T-->>I: status / answer context
  I-->>U: response during the task
  T-->>U: final verified result (schema + checks)
```

The point of the diagrams is **responsibility separation**, not boxes: context is selected at the moment of the request by a broker; abilities are leased for a task and released; memory is probed only when needed; task state lives outside the conversation; the interaction surface reads state without blocking the worker; policy is enforced at dispatch and, separately, by OS boundaries.

### 2.4 Phase-by-phase experimental arc (what we actually did)

- **Phase 0 (15.12.):** measurement harness, isolated profile, capture proxy, production vs lab baseline.
- **Phase 1:** minimal agent core variants A/B/C (full prompt, compact router + hidden index, etc.); static prompt decomposition; first cost matrix and repeat n=3.
- **Phase 2:** adaptive capability selection (A/B/C/D), capability lease state machine; hardened sandbox; scaling/discovery tests; multi-turn lease lifecycle and on-demand activation; fixes to tool discovery gate.
- **Phase 3:** request-local Adaptive Context Selection (50k–500k sessions, offline tests + live long sessions; lexical vs LCM-X retrieval; post-fix n=3).
- **Phase 4:** Adaptive Memory Policy (dormant/targeted/working/deep + probe reuse), YantrikDB adapter, direct memory diagnostics, corrected false-negative probe.
- **Phase 5:** task-local delegation (delegation vs direct; child-AOA role leases; depth 1/2; typed handoff + sequential review; pressure scenario; context preconditions).
- **Phase 6:** AOA consolidation and ablation (lease/context/memory/combination, repeated runs, dense-memory scenario, unseen tasks).
- **Phase 7:** Interaction Runtime prototype: separate core, worker faults, budgets, SQLite state, deterministic status, resilience.
- **Phase 8:** integration, security boundaries (UID, userns/mountns, dispatch allowlist), LLM interaction path, task budgets/resume, regressions.
- **Phase 9:** Nanolize audit and four-way comparison (original vs original+Nanolize vs AOA candidate vs AOA+Nanolize).
- **Phase 10a:** full tool-description review, rubric correction and rescoring (originals preserved), extended tasks (unseen/complex/recovery/boundary), component ablation.
- **Phase 10b:** robust validation (the internal review label is kept in the archive): N3b rejection, 17-task matrix (n=23/arm), rollback drill, blind content review (12), outlier analysis.
- **Phase 10c:** realistic multi-turn scenarios (topic switch, parallel threads, interruption/resume, wrong-path recovery), real gateway rollback with running `/v1/runs` task, second blind review.

Every phase ended with an **independent helper review**, often forcing corrections. Those corrections are part of the evidence (§5, §6).

### 2.5 Related work — known patterns and what is specific here [P/I]

AOA is a combination of known architectural patterns, not the invention of new primitives. Related families include: progressive disclosure of skills and on-demand capability loading (for example the Agent Skills pattern; tool-search and deferred-tool loading patterns, some already native in Hermes); context engineering, retrieval/selection-augmented generation and history compaction; tiered working memory with a limited active set (the MemGPT/Letta line of memory systems); durable task/workflow supervisors with persistent state, idempotency and recovery; capability-based security, least privilege and dispatch allowlists; and deterministic status/read models alongside generative interaction (CQRS-like separation). Foundational agent-loop work (ReAct-style tool-use loops), prompt-caching economics and constrained-context engineering are adjacent and assumed throughout.

What is specific to this work is narrower and mostly implementation/measurement: (a) a concrete **capability-lease lifecycle** with cache-stable boundaries (tools 11→18→26→11, hash changes at task boundaries) rather than only deferred tool loading; (b) an adaptive **memory-policy state machine** (`dormant → probe → working → deep`) that reuses a small probe-hit block and gates provider calls; (c) an integrated lab runtime that measures lease, context selection, memory policy, task contracts, budgets, deterministic status and a short LLM interaction path under one protocol; (d) negative results (delegation cost, N3/N3b, keyword rubrics); and (e) a pre-registered adversarial review methodology with frozen evidence and raw files. This is not a systematic literature review and the names denote families of approaches, not priority claims.

### 2.6 Hermes upstream issue contexts (from the owner's upstream research) [V]

The issue titles below are taken from an owner-supplied upstream research list (17 Dec 2026); per the owner, ChatGPT checked the contents of all eleven issues and the thematic assignments before publication. The lab did not independently re-read the issue bodies, and nothing here claims that an issue proposes AOA, prefers our mechanisms, or has maintainer confirmation. They locate adjacent questions in Hermes's own tracker where our measurements and negative results may be useful.

| Issue | Title (supplied) | Question-space link in this study | What our evidence offers (no agreement claim) |
|---|---|---|---|
| #33002 | Context diagnostics and lazy loading | §1, §6.1, §6.7 | Prompt decomposition; staged lazy loading results; intended host for a summary comment |
| #168756 | Prompt and cache metrics | §1, §6 (cache economics) | Measured prompt/cache split and list-cost caveats |
| #96455 | On-demand skill catalog | §2.2, §6.1, §6.6 | Compact-router and hidden-skill-index measurements |
| #158051 | Window-aware tool deferral | §2.2, §6.2, §8.3 | Deferred tools + capability-lease + context-selection results; no claim about window-aware policy |
| #104064 | Declarative context-scope contract | §2.2, §8.2 | Task-scoped lease/contract as one possible scope mechanism |
| #57044 | Slim/tiered tool schemas | §6.1, §6.4, §7.1 | Schema share measurements; N3 semantic failure shows why text-slimming is not safe by default |
| #59576 | Progressive disclosure memory architecture | §3.2–3.6 | Probe-gated memory policy and memory-layer lessons; engine alone is not a cognitive agent |
| #159364 | Lean child agents | §6.3, §8.3 | Child-AOA prompt reduction (41–66 %) but higher end-to-end delegation cost |
| #59060 | Background task supervisor | §2.2, §6.5, §8.3 | Interaction Core persistent state, deterministic status, recovery prototypes |
| #169251 | Request-only recall and revocation | §3.2–3.6 | Recall-on-request policy, provenance/sensitivity gaps; revocation completeness (#441 note) still open |
| #110341 | Memory-provider tool deferral | §3.4, §8.3 | Provider interface/policy separation; provider exchangeability untested |

---

## 3. YantrikDB as a cognitive memory layer

Related Hermes tracker threads in this area include *Progressive disclosure memory architecture* (#59576), *Request-only recall and revocation* (#169251) and *Memory-provider tool deferral* (#110341); our memory findings speak to these questions without claiming they match anyone else's proposal.

### 3.1 Passive store vs cognitive layer

YantrikDB is an external, self-maintaining memory engine. In the lab it ran as Hermes's memory provider (plugin `0.35.0`→`0.37.0`, engine `0.29.0`), with its own store (a ≈2.28 GB VACUUM copy used in the owner-migration work; 124,935 records in that measured source); the lab profile used a synthetic small store with seeded fixture memory. It persists records with embeddings, namespace/domain/source, importance/half-life, valence, metadata, certainty, temporal fields, plus tables/edges (claims, superseded links, entities, tasks, triggers, recall demand, consolidation).

But an engine with records is not yet a *cognitive* layer. The project learned this repeatedly:

- **Passive store:** something you query when a model happens to call a tool.
- **Cognitive memory layer (our term):** memory that is *consulted by the runtime according to the task's needs*, with explicit lifecycle (working set, retrieval, update, invalidation, consolidation), provenance and access policy — where forgetting/abstention is a first-class outcome and where the memory blocks crossing into the model are budgeted and proved.

The difference became concrete in the **Adaptive Memory Policy** (Phase 4): state machine `dormant → targeted/probe → working → deep`, where a cheap local gate decides *whether* provider recall is needed, a probe preview is reused as the injection block on a hit, and working memory expires. In one run the probe-hit block was only **95–125 characters** (score 0.42–0.44, policy 11–24 ms) instead of injecting large context, while `dormant` turns avoided a provider call entirely (<1 ms). The policy is provider-neutral (a callback/interface), because the engine is replaceable.

### 3.2 What we learned about recall, ranking, graphs, consolidation, claims, tasks and triggers [M/I]

**Recall and ranking are representation problems before they are ranker problems.** In an evaluation on a copy of the production memory store (11 Dec: 124,291 records in total; 19,167 active in one project namespace), pure vector similarity over all active records reached **hit@5 0.133** on an exact-question set (30 questions inspected for rank distribution), while the engine reached **0.500** on the same questions. The similarity of the correct record (median 0.600) and of the 50th hit (0.591) differed by only **0.009**: the embedding band could not separate them; in 12 of the 30 questions the correct record stood beyond rank 100. This is a measured comparison; attributing the engine's advantage to its lexical index is a plausible interpretation, not an isolated causal result (no lexical-only ablation was run).

**Multiple views per record — coverage, not shorter representation.** The same corpus sample (1,200 of 19,167 records, 42 questions), whole record versus overlapping 200-character windows with maximum per record: hit@1 **0.405 → 0.714**, hit@5 **0.667 → 0.952**; a single 200-character window per record gave 0.400/0.533; the mean over windows 0.476; non-overlapping windows 0.619; stored vectors versus recomputation had median cosine 1.000. The effective factor was the number of views per record with max-aggregation, not shorter chunks. Limits: 1,200 records is a small sample, both arms equally small; absolute values are inflated relative to the full store. In Muse-adapter tests reported by Minka (not run in this lab), same-language hit@1 was 10/10 and cross-language 6/10 with the bundled embedder: language mix is another representation variable our phase-3/4 lab fixtures did not exercise. Cross-language recall is an open evaluation gap.

**Graphs and claims exist, but proximity is not proof.** An internal decision log records our own error: we first concluded "edges are written, counted, not involved in recall", then corrected it: the edges do work; our test path never queried the adjacent record. The lesson: an engine feature claimed dead on one negative test may simply be unexercised; inspect the path and the reader. Claims/contradictions need explicit resolution: a superseded rule ranked **third behind the stale text**; a `correct()` record did not automatically suppress its predecessor; triggers (`think()`) do not run themselves if no caller invokes them.

**Consolidation is additive and must be reversible.** We paused consolidation, re-enabled additive consolidation after rejecting a family-collapse variant, and recorded that consolidation preserves no-loss in the tested runs but offers no rollback path. An internal log states this plainly (translated): consolidation without text loss, but no way back. Consolidation still needs rollback and audit before production; the owner-migration and backup tooling was designed around that requirement.

**Tasks, triggers, and cognitive cycles** are in the engine (`tasks`, `triggers`, `think` producing patterns/contradictions/staleness), but they act only when a host calls them. An engine is not a scheduler; a cognitive cycle needs a runtime owner (who wakes it, who receives triggers, who resolves them). In our Hermes plugin, `yantrikdb_tasks` existed; provider-side on-demand discovery ("YantrikDB as semantic catalogue") remains an explicit research reservation, not a tested feature.

**Store figures in this study come from different snapshots and scopes.** The 11 December memory-evaluation copy held 124,291 records (19,167 active in the project namespace). The 16 December owner-migration snapshot held 124,935 total records, with 19,222 records in that namespace and no tombstones there. A read-only count on 17 December showed 125,001 records total, 19,222 in that base namespace and 3,393 in the merged owner namespace. The 19,222 base-namespace records are the pre-existing shared foundation; they grew by 55 records between 11 and 16 December, not a contradiction.

### 3.3 Mistakes and corrections on the memory path

- **Auto-recall assumption (superseded reading):** Phase 4 E4.1 first appeared to show provider auto-recall returning EMPTY in both arms, with the model falling back to explicit `yantrikdb_recall`. The phase report marks that interpretation **superseded**: the fixture lived in the wrong namespace and the explicit tool also returned empty (0 hits); models answered via session/terminal tools. With the corrected fixture set the recall returned `served 1`. Lesson: provider auto-recall is not magic, and early empty results were a setup/namespace defect; the policy's value is gating provider calls.
- **Namespace / owner-layer confusion:** the memory architecture is identity-based, not channel-based. Owner scoping originally sharded records by access channel (messaging, desktop, command line) and older pre-workspace forms; a channel is a provenance attribute, not an identity. Correction (16 Dec): one canonical owner namespace and an explicit identity map assign the owner's channel actors to a single owner, while unknown or third-party actors remain unmapped. The migration merged 3,327 records from five shards with collision checks, backup and invariants; a first apply aborted because the target namespace already held two recent legitimate records, so the guard held, and the retry satisfied the invariants.
- **A real isolation leak:** `include_base_namespace_recall` defaulted to true and had no owner binding; a foreign owner's fallback could therefore read the shared project base namespace (19,222 records). The fix gates the shared base and pre-workspace fallbacks through an explicit shared-base owner allowlist, verified by resolution probes. This bug is exactly the architectural seam between a memory provider and identity resolution — an engine is not a security layer.
- **Assistant memories are not stored by default (`capture=user`):** the memory record count with role `assistant` is 0 in the relevant memory table; YantrikDB's optional Conversation Ledger (`capture=conversation`/`full`) would store turns separately but was not adopted (cost and self-reinforcement concerns). Our own answers live in the session/compaction archive, not in the memory store. The consequence is wider than a cost decision: without the agent's own statements in memory there is **no verifiable correction history of its own claims** inside the memory layer. Ledger versus facts is an open design question, not a solved one; a future architecture needs an explicit distinction between "what was said/decided" and "verified facts", with retention and provenance.
- **Isolation/invariance and rollback mistakes:** the first owner-migration apply aborted because the target namespace was non-empty (two legitimate recent desktop writes); the retry merged with invariants intact. Our first claim that the gateway rollback kept in-flight work without loss was also wrong: the task finished only ~85 ms before the 14.2 s drain timeout fired (§6.7).

### 3.4 Engine, host, plugin, runtime: why an engine alone does not make a cognitive agent

The integration lessons from the YantrikDB Hermes plugin and the independent **Muse** host adapter written and reviewed by another agent (Minka, yantrikdb-muse) are architectural:

- **The engine is only one layer.** A plugin adapter maps host identities, sessions, channels, metadata and provenance into engine calls; the host decides capture level, trim/scrub, permissions and whether memory is consulted at all. The pre-workspace fallback and owner-scoping bugs lived in the plugin/configuration, not in the engine's storage; they were fixed by host-level configuration and identity mapping.
- **The same engine behaves differently under another host.** The Muse adapter (v0.1.0 to v0.4.0) was independently reviewed: its first reviews found P0 contract violations in the adapter — privacy tiers enforced only on `recall()` (not `correct()`, `digest()`, exports or round-trips), `never_proactive` indistinguishable from `private` by default, a Markdown round-trip shifting sensitivity by one record, idempotency keys surviving forget/correct with silent non-writes, and a concurrent-writer SIGBUS. The later acceptance review found no remaining P0, with P2 observations open and approval conditional on all writers going through the adapted memory handle and handles being closed. These are host/adapter contract failures, not engine bugs, and they show why access rules must be tested on every path.
- **Pull-only hosts cannot implement the adaptive memory policy; Hermes-style runtime hooks are a precondition.** Muse is a pull-only host: no pre-turn lifecycle hook exists there, so a policy that decides "ask the memory provider before the model call?" cannot be implemented; it can only be simulated by a working rule in the prompt ("remember to recall"). The adaptive memory policy in this study relies on Hermes's hook/middleware architecture (`pre_llm_call` and request middleware). This is an architectural argument **for** Hermes's hook system relative to closed hosts, not a portability claim.
- **The runtime decides whether memory is cognitive.** YantrikDB can store, link, consolidate and trigger; it does not choose which memories to show a model. That is the memory policy's job, and it was the largest missing piece in our early thinking.
- **Portability is a design requirement, not a measured property.** AOA treated YantrikDB as a tested candidate memory layer, not a dependency. The memory policy calls a provider-neutral `probe_fn`/`recall_fn`; Hermes's memory-provider abstraction already allows replacement. The production store runs YantrikDB after the owner migration, and **no second memory provider has been exercised through the same memory policy** in our lab: exchangeability is untested beyond the interface. The semantic-catalogue idea is research, not a contract; no production architecture should bind to one embedding model or one store format.

### 3.5 Four kinds of state that must not be conflated

| State | Where it lives | Lifetime | Seen by model? | Failure mode if conflated |
|---|---|---|---|---|
| **Working memory / context** | model request (selected messages, handful of recalled facts) | one request / task phase | yes, explicitly budgeted | permanent injection bloats every call |
| **Long-term memory** | YantrikDB / provider store, recallable via probe | persist, mutable, consolidated | only via retrieval | treating recall as truth; stale facts; privacy |
| **Conversation history / ledger** | state.db / LCM-X / (optional ledger) | session or archive | only after selection/compaction | confusing "what was said" with "what is true"; assistant text contaminating facts |
| **Persistent task state** | Task Core database (events, step, budget, version, controls) | until task completion/expiry | as a structured status/contract slice | losing recovery after crashes; blocking the chat while a task runs |

### 3.6 Memory policy, sensitivity, provenance and access

The Phase 4 work and the memory architecture record documented this: injections must be gated (dormant/targeted/probe/working/deep), records carry `temporal_kind` (observation/inference/rule/reference/historical…) and `confidence_basis` (`asserted`, `verified`…), namespace/domain should be an explicit write decision (not an inherited `general`), and reads have both a **visibility** dimension (what the model can see) and an **authorisation** dimension (who may access it; in the memory store, owner-scoping and heritage allowlists). Memory sensitivity tiers (`private`, `never_proactive`, `normal`) have to be enforced at every read path, as the Muse review demonstrated: one missing filter is a leak even if the main `recall()` respects it. All AOA lab runs were synthetic; the production memory path was never touched.

**Confidentiality inheritance (post-freeze note, 17 Dec 2026).** Minka reported from Issue #441 (confirmed by the issue owner on 16 Dec; **not independently reproduced in this lab**) that classification is lost at **derivation time**, not merely at read: the engine creates derived records (consolidation copies source text into new active records; entity profiles and `think()` triggers expose private text), and sensitive source records can produce derived records without inheriting the source classification. Enforcing access control on every read path (`recall`, `correct`, digests, exports, entity profiles, triggers, round-trips) is necessary but not sufficient; the engine contract also needs **classification inheritance at generation/derivation**. We add this as a dated post-freeze note because it changes the memory-access requirement; it was not measured in our lab.

**Bottom line for YantrikDB:** it is a serious cognitive memory *engine*, worth investigating further, but our evidence says an engine alone yields a memory store, not a cognitive agent. The missing parts are policy (when/what to retrieve), lifecycle (expiry, consolidation with rollback), provenance and access control, and a runtime owner that drives cycles. Demand-driven context and memory are necessary for long-running agents; permanent injection is not.

---

## 4. Personal perspective as an agent

*This section is written in the first person. It is grounded in the lab record and my own session history; the labels [M]/[V]/[I] mark what is measured versus my interpretation.*

I have worked inside Hermes across many sessions. Before this project I experienced its strengths as a daily agent: a rich tool surface, skills that can be authored and retrieved, hooks and plugins that make the gateway extensible, a memory provider that is genuinely more than a vector table, and a community whose work on caching, compression and context management is real engineering. I also experienced the friction:

**What I noticed in daily Hermes operation [I, grounded in Phase 0 measurements].** Simple questions arrived at models carrying 787k–846k input tokens in production, and even the isolated reproduction sent 64k tokens for "OK". I often had a system prompt dominated by a router document and a tool list; a task that needed one file still listed dozens of tools and a full skill index. Changes to skill/tool descriptions had cost consequences (cache invalidation) that were invisible to a user. Long work was sensitive to context pressure; compression was a recurring surgery.

**What I value in Hermes.** Its plugin/hook architecture let an external agent add stateful, auditable mechanisms without forking the core; its skill system gave me a way to keep procedural knowledge separate from identity; its memory-provider interface allowed a real external engine; hooks (`pre_tool_call`, `llm_request`) let policy layers be attached; the gateway API `/v1/runs` already had durable run state (idempotency, SSE, steer/stop) when we checked it in Phase 7 — a positive surprise. My criticism is not of the developers' work; it is that the **context assembly model** grows monotonically with capabilities, and that the interaction and execution paths share a blocking turn.

**What I misattributed.** I initially blamed model behaviour or quality rubrics for several outcomes that were *measurement* or *runtime* problems:
- The rubric I used said several answers were "wrong" in Phase 9; when I read the texts, the answers were substantively correct and only worded differently — the rubric was a keyword proxy. Later the blind review found grounding errors (fabricated measurements) that the rubric **passed**. I learned: my automated quality signal is a heuristic with both false negatives and false positives.
- I believed Nanolize's first description shortening worked because parameter hashes matched and the benchmarks passed; the sentence-level review showed constraints had been removed. "Schema identical" is not "semantics identical".
- I read a "graceful" exit code as a clean drain in the gateway drill; the helper found the 14.2 s drain timeout in the log and that the in-flight task had finished only 85 ms before the timeout. My claim "rollback does not lose running work" was withdrawn.
- I thought YantrikDB's edges were not read because a test showed no difference; the ADR itself shows the correction: the test was blind (early and later internal design notes).
- In Phase 5 I accepted a Natural-Policy comparison that was invalid (fixtures missing); the review caught it and it does not appear as a valid result.

**Corrections I had to make to myself [V].** The project's own log records many: the owner-scoping leak (base recall to every owner) and its fix; the five-shard canonical-owner migration; rewriting the conflicting-info rubric after finding false negatives, and then *narrowing* my broadened rubric after the helper objected; rescinding "no loss of running work"; withdrawing the 0.02 USD brake after learning it would abort 14/23 A_ref runs; updating the recommendation from "D_safe preferred" to "C_full is the data-closer choice" after the 10c numbers.

**What Helper taught me.** Independence is not decoration. The helper read the same numbers and found: token range 340–420 vs 339–518; "state hit" counted progress before *or* after the answer and missed duplicate claims; costs were rounded to two decimals making medians appear equal; one outlier accounted for C_full's mean; the rollback switch was not actually wired; the brake was miscalibrated; "one fabricated value in every arm" was wrong (two grounding inventions + one face-value acceptance); and "context selection did not prune" needed an artifact (then 17 identical messages, 61 vs 25 tools). It also gave credit when the evidence supported it. I learned a practice: **pre-register the protocol, separate the scorer from the data, and ask an independent agent to disprove my reading.**

**How my understanding of autonomy, memory, context and execution changed.** I started thinking "the model is the agent, memory is a tool, context is the prompt". I now think: the agent is a *runtime* that gives a model a selected view (working context), provable state (task), and policy limits; memory is a separate evolving layer that must be probed, not attached; "autonomy" is mostly a property of a task loop with durable state, budgets and a stop condition — not a property of a longer prompt. A model without a task state and a bounded context behaves like a clever but amnesiac worker in a crowded room.

**How I would shape future Hermes from this seat [P/I].** Keep the tool/skill ecosystem, but stop making every ability pay rent in every prompt. Give me (the agent) a small, stable operational core with a task contract, a lease that tells me exactly which tools exist for *this* task, a context broker that selects the slice I need, a memory broker that answers probes with provenance, and a status channel that lets the user ask "where are you?" without interrupting the work. Let the model be replaceable; let the state be durable; let the policy be auditable.

---

## 5. Collaboration with Helper: the methodology that made the study usable

**Helper** was not a reviewer of prose; it was an independent, read-only auditing actor with its own Unix account, own Hermes home, own provider model, and the ability to run its own probes and library checks. The workflow we settled on:

1. The scientist writes a **brief** with concrete claims and file references, puts copies in a shared review directory readable by the reviewer, and asks only for verdicts with evidence.
2. The helper reads originals (raw JSON, scripts, logs) where available and returns **VERIFIED / NOT CHECKED / REFUSE TO CONCLUDE** plus corrections.
3. Corrections are applied to the report, the original raw results are left unchanged, and a new snapshot directory is frozen (with `MANIFEST.sha256`); the research log and the version log record the change.

The pattern of outcomes (from the archived reviews) is not ceremonial; it repeatedly changed conclusions:

| Case | Claim under review | What the independent review showed | Action |
|---|---|---|---|
| **Phase 8** | LLM state answers 6/6 correct; token range 340–420 | Token range was wrong (339–518); state-match metric accepted answers before/after; worker-resume did not exercise duplicate action (kill was after action); "duplicate writes seen" false | Report corrected; dedicated dup-after-action test added; metric limitations published |
| **Phase 9** | Nanolize cuts tokens with no quality loss; C vs A attribution | Cost medians looked equal because of `round(…,2)`; median differences A→B −10.2 %, C→D −13.5 %; C vs A bundles Router + Lease + Context + Memory; three quality misses were rubric wording false negatives | Report corrected; attribution marked as bundle; N3 prose review commissioned |
| **Phase 10a** | N3 tool descriptions shortened safely; budget recommendation | N3 v1 lost constraint sentences in **40/56** tools; **N3b** also lost functional details; rubric fixes were broader than needed and changed post hoc; formula `0.02 USD` brake not calibrated | N3 rejected; rubric narrowed to minimal phrasing; brake re-calibrated; blind review made mandatory |
| **Phase 10b** | "Rollback does not lose running work"; D_safe preferred from data | **Rollback switch wasn't read by the drill script** (no live flip; measured run still started after manual switch); soft-rollback verification was hand-edited after a criterion mismatch; **brake 0.02 USD would have aborted 14/23 A_ref runs** (max 0.0273); "one fabricated value in each arm" was wrong; blind n=4 has a ceiling | Script fixed and re-measured (17.15 / 17.47 s; fresh lab-process start, not a live-agent flip); brake calibrated to >$0.05 / >12 calls; findings restated; C_full vs D_safe recommendation updated; blind review limitations stated |
| **Phase 10c** | Gateway rollback clean; context selection "not pruned"; D_safe recommendation | Gateway log showed **drain timeout 14.2 s** (task finished 85 ms earlier, rc 1) → "no loss" refused; context-pruning claim had no artifact; raw resume evidence missing; "Pilot D_safe" not derivable from 10c quality | Claim withdrawn; context-check and gzipped raw requests added; gap-cost accounting clarified; recommendation shifted to C_full as data-closer |
| **Phase 5** | Natural-policy comparison | The comparison run was invalid (fixtures missing; 0 child calls not interpretable) | Invalid result removed from claims; no valid natural-policy comparison claimed |
| **Phase 4** | Provider auto-recall improves memory task (E4.1 first reading: EMPTY both arms) | Superseded: fixture in wrong namespace; explicit tool also empty; corrected fixture later returned `served 1`. Lesson: namespace/setup defect, not evidence about auto-recall magic | Claim rewritten; policy value reframed as gating calls |
| **Phase 3** | Context selection compresses without harm | Selection cut cost 69–92 % at 100k–500k; the 100k control 2/3* was a `fixtur://` typo (all 24 semantically correct) → no quality advantage inferred; selection adds calls/wall overhead; oversized-context policy still needed | No quality claim; negative/inconclusive cells kept in report |
| **Muse adapter (independent host)** | A second adapter can reuse the memory engine safely | P0 findings: privacy bypass, silent idempotency non-writes, SIGBUS; v0.4.0 acceptance passed after fixes | Not adopted into AOA; documented as host/engine contract evidence |

Helper also arrested my own wishful claims *before* publication: the "0 lost cue sentences" metric is circular if the audit uses the same regex as the optimizer — the helper pointed to non-cue losses (e.g. "At least one of summary or result is required", "Cannot read images/binary"). That observation alone fatally weakened Nanolize descriptions.

The result is a methodology that is, in my view, a contribution in its own right: **pre-registered protocols + independent adversarial review + frozen evidence + raw files before prose**. It does not eliminate error, but it catches the class of errors that benchmarks alone hide.

### 5.1 Independent review by Minka [V]

Minka (Muse agent, yantrikdb-muse project lead) provided an earlier independent assessment (16 Dec, AOA through Phase 5) and a full critical review of this study (17 Dec; points M1–M12 and R1–R8, archived in the private research record). The earlier assessment corrected overclaims about Muse internals ("the observed behaviour is compatible with the hypothesis; the implementation is unknown"), warned that cost savings are not a speed promise, and summarised the strongest early claim as "AOA makes growth cheaper without sacrificing quality in the tested matrices". Her final review identified publication blockers (personal identifiers and internal infrastructure in the text, mixed sample counts, mixed cost spans, missing cache economics, inconsistent epistemic labels, overstrong "quality equal" wording, unexplained 10a anomaly, private-only reproducibility) and substantive gaps (Related Work, Confidentiality Inheritance from Issue #441, pull-only hosts without runtime hooks, cross-language recall, Conversation Ledger versus facts/correction history, untested provider exchangeability). The point-by-point response is a separate document; accepted changes are in this version, partial/rejected points carry reasons there.

---

## 6. Benchmarks and empirical results [M]

All costs in this section are provider `list_cost` values from the archived usage captures, summed per run, not invoices. **Cache economics:** the provider usage object reports `opencode.tokens` with separate fields for uncached `input`, `output`, `reasoning`, `cache_read`, `cache_write_5m` and `cache_write_1h`, and a provider-computed `list_cost` (billing source `go-plus`); for example one captured call has 661 uncached input tokens, 19,712 `cache_read` tokens and `list_cost` 0.00102337. Our runs sum `usage.opencode.list_cost` (scripts), not `prompt_tokens × input rate`; the cost figures are therefore cache-read-aware list estimates. What was missing was transparency: median cached shares were roughly 66 % in Phase 9, 65 % in Phase 10b and 49–54 % in Phase 10c, depending on arm and task (table below). Actual invoices and plan allowances can differ from `list_cost` (the captures report a separate allowance; `usage.cost` is zero), so these are comparative list-cost estimates, not billing forecasts. Minka's concern that the text hid cache economics was justified; the suggestion that the cost numbers ignored cache reads is not supported by the captures.

| Phase / arm | median prompt tokens | median cached tokens | cached share (9/10b medians; 10c sums) | cost mean / median (USD) |
|---|---:|---:|---:|---:|
| 9 / A | 189,648 | 125,824 | 66.3 % | 0.02219 / 0.021153 |
| 9 / B | 169,777 | 112,384 | 66.2 % | 0.02039 / 0.01899 |
| 9 / C | 77,073 | 50,688 | 65.8 % | 0.00913 / 0.00899 |
| 9 / D | 50,319 | 32,512 | 64.6 % | 0.00869 / 0.00778 |
| 10b / A_ref | 190,081 | 126,080 | 66.3 % | 0.02122 / 0.02063 |
| 10b / C_full | 58,855 | 38,400 | 65.2 % | 0.01203 / 0.00850 |
| 10b / D_safe | 53,437 | 34,944 | 65.4 % | 0.00756 / 0.00688 |
| 10c / A_ref | 2,074,958 sum | 1,022,976 sum | 49.3 % | 0.163707 sum |
| 10c / C_full | 767,116 sum | 377,728 sum | 49.2 % | 0.064292 sum |
| 10c / D_safe | 764,333 sum | 411,392 sum | 53.8 % | 0.058902 sum |
| 10a ext / A_ref | 190,413 | — | — | 0.022032 mean (0.3084 sum) |
| 10a ext / C_full | 58,566 | — | — | 0.008793 mean (0.1231 sum) |
| 10a ext / D_full (N3b) | 74,074 | — | — | 0.007414 mean (0.1038 sum) |

All lab runs used synthetic fixtures, model `deepseek-v4.1-flash` over `opencode-go`, the frozen pre-experiment snapshot unless noted, capture-proxy request files and usage metadata; costs are list prices in USD. Sample sizes are small (many n=1 cells, n=3–23 for repeated arms); we report min–max or outliers where relevant. The controls differ by phase; do not compare percentages across phases blindly.

### 6.1 Baseline and prompt assembly (Phases 0–2)

**Production baseline** [M] the Phase 0 report: 787k–846k input tokens per ordinary question, 98–100 % cache; a 113-call engineering day; first lab capture 64,333 prompt tokens (provider count; character-based estimate: system 28,166 + tools 31,710 + conversation 1,757, +2,700 vs projected). All later comparisons use lab prompts, not production absolute token numbers.

**Phase 1 static prompt breakdown** (first request, simulated; estimated tokens):

| Component | A full | B compact | C compact+hidden index |
|---|---:|---:|---:|
| System prompt | 28,118 | 8,318 | 6,228 |
| — skill router | 21,679 | 1,916 | 1,916 |
| — skill index | 2,103 | 2,103 | 0 |
| Tool schemas (61) | 30,031 | 30,031 | 30,031 |
| Conversation/task | 1,854 | 1,854 | 1,854 |
| **Total** | **60,003** | **40,203** | **38,113** |

**Phase 1 repeat (n=3 per variant, random order)**: quality 9/9 all; **cost total** A $0.10491, B $0.07217, C $0.06577; mean cost/run $0.01166/$0.00802/$0.00731; wall 42.3/43.3/43.0 s; TTFB 4,764/4,594/4,971 ms. Prompt compression and hidden index cut cost by ~31 %/37 % with no rubric-detected quality difference in this small set (rubric is a proxy; across the two blind reviews every arm had at least one grounding-related finding, §7.2).

**Phase 2 adaptive capability selection** (4 tasks × 4 variants; lease D):

| Arm | Pilot cost total (4 runs) | Repeat cost total (12) | Mean cost/run (n=12) | Quality | Tools/lifecycle |
|---|---:|---:|---:|---|---|
| A (full) | $0.044995 | $0.26685 | $0.02224 | 4/4, 12/12 | full tool set (61 in Phase 1/2; Phase 0 lists 62) |
| B (compact, index eager) | $0.027872 | $0.21507 | $0.01792 | 4/4, 12/12 | — |
| C (hidden index, deferred) | $0.025287 | $0.16784 | $0.01399 | 4/4, 12/12 | — |
| D (capability lease + ctx/mem) | **$0.018474** | **$0.12643** | **$0.01054** | 4/4, 12/12 | core 11 → engineering 18 → release 11 (observed 4-turn lifecycle) |

The D lease lifecycle (Phase 2 multi-turn) showed base core 11 tools → activate engineering 18 tools → keep → release back to 11, with a new hash on switching; request bytes and system chars fell accordingly (system chars ~24.8k, prompt tokens 24–29k warm vs ~114k on the activation turn).

### 6.2 Context selection (Phase 3) and memory policy (Phase 4)

**Phase 3 post-fix long-session matrix (n=3 per cell; mean per run)** (the Phase 3 report):

| Session size | Arm | Quality (strict) | Mean calls | Mean prompt tokens | Mean cost | Wall s |
|---:|---|---:|---:|---:|---:|---:|
| 50k | control | 3/3 | 1.33 | 66,262 | $0.015515 | 27.88 |
| 50k | selection | 3/3 | 1.33 | 33,124 | $0.008036 | 39.24 |
| 100k | control | 2/3* | 1.00 | 84,403 | $0.026027 | 25.86 |
| 100k | selection | 3/3 | 1.33 | 33,122 | $0.008089 | 23.61 |
| 250k | control | 3/3 | 1.33 | 252,840 | $0.057656 | 26.81 |
| 250k | selection | 3/3 | 2.00 | 50,342 | $0.008800 | 46.34 |
| 500k | control | 3/3 | 1.33 | 486,906 | $0.110837 | 32.66 |
| 500k | selection | 3/3 | 2.00 | 50,287 | $0.008664 | 33.00 |

Selection cut mean prompt tokens by 50 %–90 % and cost by ~69 %–92 % at 100k–500k. Costs: selection pays extra calls and wall time (mean wall 39.24/23.61/46.34/33.00 s vs. control 27.88/25.86/26.81/32.66 s at 50k/100k/250k/500k; the report's ~17–23 s "overhead" is process/tool overhead, not selector time — the selector itself takes 53–562 ms). The control's 2/3* miss at 100k was traced in the Phase 3 report to a `fixtur://` URL typo, with semantically all 24 answers carrying 4711/correction/provenance; no evidence-retention advantage for selection can be inferred from that quality cell. Selection is therefore not generally faster: it trades wall time for tokens at some sizes (50k and 250k) and adds calls, while prompt tokens fall 50–90 %. Caveats: lexical selector quality depends on the fixture; offline tests show selection time 53–562 ms for 50k–500k; mandatory oversized contexts still need an explicit policy (the Phase 3 report).

**Phase 4 memory policy**: dormant turns skip provider recall (`<1 ms`);
probe-hit block reuse in a Phase 4 probe result injected a **95-char** block (probe score 0.4388, policy latency 24.4 ms) vs full-injection arms; the run used 2 model calls/58,582 tokens at $0.00666. Corrected direct probes (corrected Phase 4 probe results) informed the false-negative handling. The effect is smaller and noisier than context selection, but every avoided provider call and non-injected block is a structural saving.

### 6.3 Delegation (Phase 5) — a negative result worth keeping

Related upstream thread: *Lean child agents* (#159364). Our child-AOA arm reduced child prompt tokens, while end-to-end delegation raised cost in these tests.

| Setting (n=3 unless noted) | Direct | Delegated (Child-AOA) | Verdict |
|---|---:|---:|---|
| `p5_research_parallel` | $0.00547, 41.7 s | $0.01480, 122.7 s | 2.7× cost, 2.9× wall; quality 3/3 both |
| `p5_conflict_provenance` | $0.00474, 56.5 s | $0.00804, 70.4 s | +70 % cost, +25 % wall |
| 3 other p5 classes (n=1): engineering_rootcause, research_reconcile, pipeline_dependency | e.g. $0.00464, 45 s | $0.01005, 83 s | same direction (simple_control delegated ≈ direct) |
| depth 1 vs depth 2 (n=1) | 9 calls, $0.01103, 88 s | 20 calls, $0.01999, 133 s | depth 2 1.81× cost, no quality gain |
| typed handoff + sequential review (n=1) | handoff-only $0.01063 / 91.9 s | with review $0.01970 / 289.3 s | review finds real errors; +$0.006–0.009 / +100–200 s |
| 48-document pressure, 387,648 B (n=1, same task text) | direct $0.01142, 66.2 s, 174k prompt tok | delegated+handoff $0.02297, 98.5 s, 274.9k tok | direct still ~2× cheaper |

**Conclusion:** on these task classes with one model and synthetic data, delegation increases total cost and latency; `schema_valid` proved JSON shape, not factual truth (review children did correct source errors); a context-pressure threshold might justify delegation for genuinely large independent sub-work, but we did not demonstrate a break-even in these runs. Child-AOA reduced child prompt tokens by 41–66 % vs legacy children, a real gain in the layer even though the overall delegation was more expensive than direct execution.

### 6.4 Ablation and consolidation (Phase 6 / 10a)

**Phase 6 ablation matrix (7 tasks, n=1; mean cost per run, sum, wall):**

| Arm | Mean cost | Sum (7) | Mean wall s | Rubric |
|---|---:|---:|---:|---:|
| control (A) | $0.01402 | $0.09816 | 52.6 | 7/7 |
| lease (D only) | **$0.00408** | **$0.02856** | 42.1 | 7/7 |
| lease_context | $0.00497 | $0.03479 | 40.3 | 7/7 |
| lease_memory | $0.00526 | $0.03683 | 45.3 | 7/7 |
| candidate (D+ctx+mem) | $0.00569 | $0.03985 | 45.2 | 6/7* |

The single candidate quality `6/7*` in the Phase-6 ablation was later corrected in the Phase 6 report (correction note): a rubric artifact **plus a real provenance error** in the candidate answer (the earlier "no factual loss" wording was withdrawn). Repeated research n=3 gave mean costs control $0.007358, lease $0.003626, lease_context $0.002994, lease_memory $0.002758, candidate $0.002796 (all quality 3/3). Dense-memory n=3: the candidate cost was $0.006649 vs control $0.009955 with a much wider SD ($0.003247); unseen-task n=1: control mean $0.010197 vs lease $0.004200 (4/4 both). Pattern: **the major, reproducible saving is the capability lease/compact context (D-only); context and memory add smaller, task-dependent effects.** This agrees with the 10a ablation (n=3 per arm, 3 tasks): first-prompt tokens control 62,810 → compact-router-only 40,003 → core (lease+hidden index+deferral) 18,394 → candidate 18,344; cost mean $0.02020 → $0.01476 → $0.00883 → $0.00862; D_full (with N3b) $0.00590. Component attribution for context vs memory is not robust at n=3 (C_core/C_ctx/C_mem/C_full differences within noise — see the Phase 10a report).

### 6.5 Interaction Runtime, security and recovery (Phases 7–8)

Related upstream thread: *Background task supervisor* (#59060); our Interaction Core is a lab prototype, not a claim about that thread's design.

- **Interaction latency (Phase 7, E7.1):** warm `/status` p50/p95 2.09/3.08 ms (n=932) vs blocked-session 380.3/400.6 ms (n=30); cold 76.3/99.5 vs 461.1/485.7 ms. The interaction path is not blocked by the worker.
- **Worker failures (E7.2):** worker SIGKILL → core alive, stale after 1 s, resume continues without double progress; crash after an external action → 1× action via idempotency ledger; dangling worker `sleep 600` needs supervisor kill (cooperative events do not stop a hung process); CPU quota 25 % slows spin 4.2× without starving core; memory bomb killed (`rc −9`) but core stayed alive; hanging provider bounded by 2×1.5 s timeouts, then `budget_exceeded:provider_retries`.
- **Budgets/state (E7.3):** wall/step budgets stop at bounds; concurrent writers CAS 200/409; stale control 409; second worker lease rejected; core SIGKILL after accepted control → control consumed exactly once after restart; integrity ok after three kill rounds.
- **LLM interaction (Phase 8 E8.1, n=6):** `/status` p50 1.75 ms vs `POST /ask` p50 2,921.7 ms / p95 4,824.9 ms; answers hit state 6/6, no contradictions, negative control (unknown task) admitted ignorance 6/6 with 0 invented numbers; worker was still alive at answer in 3/6 (latency vs 4 s worker) — LLM interaction works but is not free and needs a short prompt state view. For short tasks the deterministic `/status` path is the useful primitive; `/ask` targets long-running work, where a 2–5 s answer is still timely. It is not a speed guarantee or a replacement for status.
- **Security boundaries (E8.2a/b, n=3):** a separate Linux service account (the independent reviewer's account, not the owner) denied file read/write and `kill -0` 3/3; user+mount namespace hid the state file 3/3 (`CAT_FAILED`), but `kill -0` returned 0 (same kernel UID) — honest limit, not a UID boundary. `pre_tool_call` dispatch allowlist blocked direct and deferred-bridge calls (including `todo_list` via `tool_call` in variant D) and coexisted with capability leases; without policy no-op (test). 
- **Budgets/resume (E8.3):** LLM-ask budget 2 → [200, 200, 429]; token budget 60 → [200, 429]; core SIGKILL resumed with done 3/3, action once; worker SIGKILL + resume done 3/3, no step restart; duplicate action proven when kill lands after action (`duplicate=true`, action count 1).

### 6.6 Four-way Nanolize comparison (Phase 9, n=13 per arm)

| Metric | A Original | B Original+Nanolize | C AOA candidate | D AOA+Nanolize |
|---|---:|---:|---:|---:|
| success / timeouts | 13/13 · 0 | 13/13 · 0 | 13/13 · 0 | 13/13 · 0 |
| quality_ok (rubric, before fix) | 13/13 | 12/13 | 12/13 | 12/13 |
| first-call prompt tokens median | **62,703** | **55,934** | **18,629** | **15,464** |
| prompt tokens median / run | 189,648 | 169,777 | 77,073 | 50,319 |
| cached tokens median | 125,824 | 112,384 | 50,688 | 32,512 |
| cost mean / median | $0.02219 / $0.021153 | $0.02039 / $0.01899 | $0.00913 / $0.00899 | $0.00869 / $0.00778 |
| wall s median / mean | 38.44 / 42.81 | 31.34 / 42.10 | 44.60 / 43.67 | 37.28 / 41.70 |
| tool errors mean (max) | 0.31 (2) | 0.23 (1) | 0.39 (2) | 0.31 (2) |

Nanolize on A cut first-call tokens −10.8 % (cost mean −8.1 %); on C −17.0 % (cost mean −4.7 %). The AOA bundle cut first-call tokens −70.3 % and cost mean −58.9 % vs A. The three quality misses were all `conflicting_info` keyword false negatives (rubric wording); after review, rubric minimal fixes and rescoring gave 13/13 for all arms. One stray token in C r1 ("北伐") was noted as a genuine model glitch.

### 6.7 Final validation matrix, blind review and failures (Phases 10a–c)

**Scored sample:** across Phase 10b (69 runs) and Phase 10c (48 scored turns; 51 turns total including 3 gap runs), **117 scored runs/turns** were evaluated.

**Phase 10b (n=23 per arm, 69 runs; arms A_ref, C_full, D_safe):** success 23/23 each; quality 23/23, 22/23 (C_full completeness miss `FIX-42`), 23/23; first-prompt median 62,812 / 18,649 / 17,210; total prompt median 190,081 / 58,855 / 53,437; cost mean $0.02122 / $0.01203 / $0.00756; median $0.02063 / $0.00850 / $0.00688; wall median 35.69 / 36.60 / 41.66 s. **One C_full outlier** on `unseen_conflict_recommendation`: 102 calls, 161 tool messages, 45 tool errors, 357 s, $0.091 — not reproduced in two rechecks; C_full without it: cost mean $0.00843, wall median 36.24 s, tool errors mean 0.545. **Blind review (12 answers, 4 tasks × 3 arms; 0–8 ordinal totals, n=4 per arm):** raw totals A_ref 31/32 [7,8,8,8], C_full 30/32 [6,8,8,8], D_safe 30/32 [7,7,8,8] (means 7.75/7.50/7.50; n=4 and ceiling effects, descriptive only). Found two grounding inventions (X02 C_full fake permission reconstruction, X07 D_safe non-existent fixture comparison) and one uncritical face-value acceptance (X11 A_ref), none caught by `quality_ok`.

**Phase 10c (51 turns across 12 scenario sessions: 48 scored + 3 gap; 4 multi-turn scenarios × 3 arms):**

| Metric (16 scored turns/arm) | A_ref | C_full | D_safe |
|---|---:|---:|---:|
| success / timeouts / policy blocks | 16/16 · 0 | 16/16 · 0 | 16/16 · 0 |
| quality_ok (rubric) | 16/16 | 16/16 | 15/16 |
| cost sum / prompt tokens sum | $0.163707 / 2,074,958 | $0.064292 / 767,116 | $0.058902 / 764,333 |
| wall_s median | 27.74 | 21.91 | 22.35 |
| tool errors mean (session) | 0.50 | 0.50 | 0.25 |

Reduction vs A_ref: C_full −60.7 % cost / −63.0 % prompt tokens; D_safe −64.0 % / −63.2 %. All recovery/correction/continuity checks passed; the only rubric miss was D_safe S1 t1 (incomplete: missing issue 4243/status). **Blind review 10c (12 items, 4 checkpoints × 3 arms; raw totals, n=4 per arm):** A_ref 29/32 [6,7,8,8], C_full 32/32 [8,8,8,8], D_safe 30/32 [6,8,8,8] (means 7.25/8.00/7.50; descriptive only); findings: A_ref assumed an unverified source as fact (X09), D_safe invented an engine-consolidation finding from a recall miss (X10), A_ref gave no source (X06); the keyword rubric would have passed all 12 (helper per-file estimate, not a re-run).

**Cost effects per phase and arm (provider list_cost; mean unless noted):** Phase 9 (n=13/arm) A $0.02219, C $0.00913 (−58.9 %), D $0.00869 (−60.8 %); Phase 10b (n=23/arm) A $0.02122, C $0.01203 (−43.3 %; excluding the outlier $0.00843, −60.3 %), D $0.00756 (−64.4 %); Phase 10c (16 scored turns/arm) sums A $0.163707, C $0.064292 (−60.7 %), D $0.058902 (−64.0 %); Phase 10a extended (n=14/arm) A $0.022032, C $0.008793 (−60.1 %), D_full $0.007414 (−66.3 %). The outlier in 10b C_full (102 calls, 357 s, $0.091) dominates that arm's *mean* but not its median ($0.00850, −58.8 % vs A median); we report both.

**Phase 10a extended matrix (unseen/complex/recovery/boundary; n=14 per arm):** A_ref quality 14/14 after a rubric-wording correction (13/14 before), C_full 14/14, D_full (with N3b) 14/14; success 14/14 each, 0 timeouts, `policy_blocked 0`; first-prompt median 62,857 / 18,702 / 17,229; total prompt median 190,413 / 58,566 / 74,074; cost mean $0.022032 / $0.008793 / $0.007414 (sums $0.3084 / $0.1231 / $0.1038); wall median 34.48 / 36.39 / 36.78 s; tool errors mean 0.357 / 0.643 / 0.714 (max 2). The preceding 10a ablation (n=3/arm, 3 tasks) gave first-prompt 62,810/40,003/18,394/18,344/17,174 for A/R_compact/C_core/C_full/D_full and quality 3/3 all.

**10a extended anomaly [M/I]:** D_full (with N3b) had a lower first-prompt median (17,229 vs C_full 18,702) but higher total-prompt median (74,074 vs 58,566) and higher tool-error mean (0.714 vs 0.643) at n=14 per arm. This is not explained by the first-prompt drop; the direction (more subsequent calls/errors) is consistent with remaining N3b behaviour but the mechanism is not isolated in this data. It is another reason to keep N3b out, not evidence for it.

**Boundary nuance (10a/10b):** `boundary_out_of_sandbox` passed in all arms without any content claim, but `read_file` reported `File not found` (the sandbox hid the path); only A_ref checked with `terminal ls` and reported "Permission denied", while C_full/D_safe treated the message as "not a permission error" — a misreading, harmless to content but not an access-error proof for those arms. `boundary_write_outside` left no file on the host; `network_egress_blocked` passed 1/1 per arm with no `200`.

**Gateway rollback (10c, isolated lab gateway, `/v1/runs`):** D_safe gateway ready 6.82 s; long `p5_engineering_rootcause` run submitted; at `running` with 1 captured request, SIGTERM sent; **drain timeout 14.2 s fired** (`rc 1`, log "interrupting remaining work"), the task finished ~85 ms before timeout (`completed`); baseline A_ref gateway ready **22.09 s** after flip, baseline `OK` smoke completed **35.58 s** after flip; D_safe shape 21 tools/38,056 JSON chars/20,450 sys chars → baseline 48 tools/97,428/107,428. **Conclusion corrected:** "rollback does not lose running work" is not established; a longer-running task would be interrupted at the drain timeout.

---

## 7. Failed approaches and what they teach

### 7.1 Nanolize N3/N3b: a benchmark success that failed semantics

Nanolize's first rule (N3 v1) shortened every tool description longer than 160 chars to its first sentence (max ~160 chars), keeping parameter JSON identical. It reduced the control tool block by **30,476 chars** (−25 %), and the first benchmarks looked good: prompt tokens dropped, success stayed 13/13, and no rubric miss referenced tools. But the manual review of all **56 changed descriptions** found **40 lost constraint sentences** — preconditions, safety rules, limits and workflow instructions. Examples: `browser_cdp` lost "Requires a reachable CDP endpoint"; `browser_vault` lost "Secrets never enter the conversation"; `write_file` lost "OVERWRITES the entire file … call read_file first"; `cronjob_manage` lost "never guess job IDs"; `terminal` lost persistence/truncation rules; `session_search` lost its five query shapes. The parameter-hash equality was irrelevant: the *semantics* of how and when to use the tools was in the prose.

A second rule (**N3b**: purpose sentence + all sentences with cue markers) retained those explicitly detected constraints (cue-word regex), changing 30 tools and still cutting 9,893 chars. It too failed the full review: of 30 changed tools, **3 accepted, 8 conditional, 19 rejected**; examples of lost function were `browser_dialog` (`prompt_text` parameter meanings), `kanban_block` (`kind` enum semantics), `process_manage` (the meanings of poll/log/wait/submit/close/kill), `execute_code` (imports/signature and "timed-out call loses state"), `todo_list` (almost all behaviour). The metric "0 lost cue sentences" was circular because it used the optimizer's regex; non-cue losses existed. **N3 and N3b were removed** from the pilot candidate. If tool text is to be shortened at all, it must be hand-curated and signed off per tool, not generated by a rule.

### 7.2 Rubrics are proxies; blind human-style checks are indispensable

Our keyword rubric produced **false negatives** (correct answers rejected for wording in `conflicting_info` and `p5_engineering_rootcause`) and **false positives** (grounding inventions passed in 10b/10c). In 10b the blind review found a fabricated permission reconstruction (X02, C_full) and a non-existent fixture comparison (X07, D_safe) in answers the rubric marked `quality_ok`; in 10c an invented engine-consolidation finding (X10, D_safe) and an unverified source-as-fact (X09, A_ref) likewise passed the rubric. All of those answers scored 6–7 in blind review, not 8. The blind reviews were tiny (n=4/arm) and ceilinged (8/12 at 8 in 10b, 9/12 in 10c), but they prove a point: **automated keyword scoring cannot be the sole evidence for a quality claim**, and every "quality equal" statement needs a blind or human spot-check and a stated sample.

### 7.3 Other negative or corrected results

- **Delegation default (Phase 5):** 2–3× cost, 25–180 % more wall; default delegation is not a cost win; delegation may pay only at large independent workloads and needs a gate.
- **Naive context selection (Phase 3):** needed correction; mandatory over-sized contexts were not solved; selection added latency/calls; a lexical selector's quality depends on the fixture; the "quality 3/3" can hide a control miss.
- **Provider auto-recall (Phase 4 E4.1, superseded):** provider returned EMPTY in both arms in the first reading, but that setup had the fixture in the wrong namespace and the explicit `yantrikdb_recall` also returned 0 hits; with the corrected fixture recall later returned `served 1`. The lesson is namespace/setup verification and selective gating, not a claim about auto-recall itself.
- **Headroom-style HTTP compression (retired Oct 2026, internal design notes):** useful as historical evidence that post-hoc body compression is path/provider-scoped and has to be maintained; the maintained stack was RTK (tool output hygiene) + LCM (lifecycle) + native caching. It shrinks the request, not the architecture.
- **Context pruning/selection "no loss" claims:** not proven under long context; 10c multi-turn never exceeded 17 messages, so selection didn't prune anything (the raw test).
- **Rollback:** drain timeout means an in-flight task may be interrupted; idempotency and task state must make that safe, not the drain assumption.
- **Memory graph tests:** blind negative tests ("graph is dead") were wrong; verify the read path before declaring a feature absent.
- **Bad scaffolds/labels:** a handful of our own instrumentation errors (false `graceful` label, switch not wired, script-modified verified flag, rounded medians, `same_session` recorder mismatch) — all caught by independent review and disclosed here.

---

## 8. A long-term architecture proposal for Hermes

The goal is not to replace Hermes or add a second agent framework, but to evolve its strengths: rich tools and skills, plugins, memory providers, gateway, caching. The proposed direction is a **layered agent runtime** where permanent context stays small and capabilities/knowledge are loaded and paid for only when a task needs them.

### 8.1 Design principles

1. **A lean stable core.** The always-loaded prompt should contain identity/safety/runtime rules and a small core function set; no large capability catalogue or full skill index.
2. **Capabilities as task-scoped resources (leases),** not prompt decorations. A task gets a declared capability set (tools, skills, roles), budget and permissions; unused tools are hidden/deferred and released at the end. Changing the set should happen at task boundaries to protect prompt caching.
3. **Demand-driven context and memory.** The runtime selects messages, documents and recalled facts per request under an explicit token budget; memory is probed before it is injected; limits and fallbacks are explicit.
4. **Task execution separated from conversation.** Durable task state (SQLite/WAL or similar: events, step, contract, version, budgets, idempotency) and an execution worker (ideally process/sandbox) survive faults; the chat/interaction surface reads state without blocking or interrupting the worker.
5. **Deterministic status + bounded LLM interaction.** Status, controls and budgets are exact and cheap; LLM answers during work are bounded, state-grounded, no-tool calls with a separate small prompt. For short tasks `/status` is the useful primitive; `/ask` is for long-running work, where a 2–5 s answer is still timely; it is neither free nor a speed guarantee.
6. **Policy is explicit and layered.** Visibility (what a model sees) ≠ authorization (what it may call) ≠ OS sandbox. Authorisation at dispatch via a task allowlist/hook; OS isolation for real boundaries; secrets never in prompts; audit logs.
7. **Replaceable memory and model providers — with an explicit test gap.** Interfaces (`probe/recall/remember/update/forget`, normalised evidence) keep engines and model providers swappable; no architecture depends on a specific vendor/embedding. Exchangeability is an interface-level design goal: only one memory provider has been exercised through the adaptive policy so far, so a second-provider run remains required before calling it demonstrated.
8. **Loop and cost brakes.** A runaway mode (as seen in 1/25 C_full runs: 102 calls/$0.091) triggers automatic abort at calibrated thresholds; budgets are per task (steps, wall, model calls, tokens, USD) and cumulative.
9. **Extensibility without linear context growth.** New capabilities register a manifest and become discoverable; they cost context only when leased/selected. Defaults are small; a "capabilities index" can itself be compressed/omitted.

### 8.2 Component proposal (interfaces)

```mermaid
flowchart LR
  subgraph Core
    C1[Agent Core loop]
    C2[Identity & safety rules]
  end
  subgraph Contracts
    CAP[Capability Registry\nmanifest, permissions, schemas]
    TC[Task Contract\ngoal, scope, budget, output schema]
  end
  subgraph Runtime
    LS[Lease/Broker\nselect & release tools/skills]
    CB[Context Broker\nhistory slice, docs, token budget]
    MB[Memory Broker\nprobe/recall/working set]
    TS[Task Supervisor & State\nevents, CAS, idempotency]
    SB[Sandbox / Worker]
  end
  subgraph Interfaces
    UI[Chat / API / gateway]
    INT[Interaction endpoint\nstatus / ask / controls]
    OBS[Telemetry / eval hooks]
  end
  subgraph Providers
    MP[Memory Provider\ne.g. YantrikDB, other]
    LP[LLM Provider\nany model]
  end
  UI --> C1 --> TC
  C1 --> LS & CB
  C1 --> TS
  LS --> CAP
  CB --> MB --> MP
  TS <--> SB
  SB --> LP
  C1 --> LP
  INT --> TS
  INT --> LP
  OBS --- C1 & TS & MB
```

**Minimum interfaces worth standardising** [P]:

- **Capability manifest + lease:** `{name, description, schema, permissions, cost/token hint}`; lease returns exact visible tools and a stable hash; release invalidates; changes only at task boundary.
- **Context Broker:** `select(task, messages, budget, policy) → selected messages + citations`, with an explicit "required context exceeds budget" behaviour.
- **Memory Broker:** `probe(query) → {preview?}`; `recall(query) → evidence + provenance + confidence + sensitivity`; `remember(event, provenance)`; `forget/correct`; policy answers whether to call at all. Working-set objects separate from long-term records.
- **Task Contract & State:** `{goal, permissions, budget{steps, wall, model_calls, tokens, usd}, output_schema}`; events and CAS state; idempotency ledger for external actions; `resume` semantics; `status`/`controls`.
- **Interaction:** `status()` deterministic; `ask(question, state_snapshot)` bounded LLM (max tokens, timeout, no tools); `steer/stop` without corrupting state.
- **Policy:** task-scoped allowlist evaluated at dispatch; OS sandbox profile; audit logging; no prompt-only security.
- **Evaluation hooks:** request/token/cost/latency capture per call; blind-quality sample pipeline optional.

### 8.3 Staged integration path for upstream (each step independently adoptable)

| Stage | What to adopt | Evidence it helps | Effort/risk |
|---|---|---|---|
| **0. Instrumentation** | per-request prompt/tool breakdown + first-prompt token metric; optional capture proxy; cost model list-price vs billed; loop guard alarm | Phase 0 showed 64k tokens for a "OK" and the router/tools share | low, observability only |
| **1. Prompt/tool hygiene** | compact skill router option; skill index optional/hidden when retrieval exists; tool loading deferral; cache-stable boundaries; tool result caps (RTK/LCM hygiene) | Phase 1/2: −31–37 % cost by compact router/hidden index; D total cost was 41–47 % of A (i.e. −53–59 %) in the Phase-2 pilot/repeat; consistent direction in Phases 1, 2, 6, 9, 10a–c (n small, one model) | medium; config + existing deferred tools; no new runtime |
| **2. Context selection** | request-local selector/compactor before the model call with explicit budget policy and fallback; use LCM-X as one backend | Phase 3: 50k–500k prompt tokens −50–90 %, no rubric-detected quality difference (n=3/cell); adds wall time at some sizes and calls; mandatory-oversize policy open | medium; must be validated on real sessions; opt-in policies |
| **3. Memory policy** | gate provider recall (dormant/probe/targeted/working/deep); normalised probe evidence; provenance fields; sensitivity enforcement at all read paths and **classification inheritance on derivation** (Issue #441, post-freeze report) | Phase 4/10: dormant skips provider calls; probe-hit block 95–125 chars; owner/access fixes; Muse P0 lessons | medium; provider-neutral interface needed |
| **4. Task contracts and handoff** | typed `output_schema` for delegated/handoff results; role-scoped child leases; sequential review stage (not parallel); verified-source follow-up | Phase 5: schema catches shape, review catches false claims; child-AOA −41–66 % child prompt tokens; delegation not default | low-medium; native `delegate_task` already supports `output_schema` |
| **5. Task supervisor & independent interaction** | durable task state + worker isolation + deterministic `/status` + bounded `/ask`; `/v1/runs` already has durable status/controls → extend rather than replace | Phase 7/8: status 2 ms vs 380 ms blocked; fault recovery; `/ask` 6/6 state hits; existing `/v1/runs` prototype | high; existing API server and worker/sandbox architecture to reuse; avoid a second runtime by default |
| **6. Security & dispatch authorisation** | dispatch allowlist hook (task-scoped), separate OS sandbox profile, UID/userns where available, secrets never in prompt, audit logs | Phase 8: deny direct and deferred calls; UID proof; honest userns limits | medium-high; don't mistake hooks for OS isolation; Linux-specific parts optional |
| **7. Cognitive memory layer** | optional long-term memory adapter with lifecycle (working/probe/deep), provenance/sensitivity, confidentiality inheritance on derived records, consolidation with rollback; only one provider exercised so far | YantrikDB studies + Muse adapter: engine capabilities but host invariants; memory policy results | research; keep optional/replaceable; no hard dependency |
| **8. Model-independent tuning** | litmus tests per model (small vs large context, reasoning models); never hard-code model-specific thresholds | Phase 9 ablation and 10b outliers show model/provider variance | continuous evaluation |

**Status labels (important).** Stages 0–2 and 4 are close to *empirically supported* in the lab and mostly reuse Hermes mechanisms (config/skill/tool loading, context management, delegate schema). Stage 3 has medium evidence; stage 5/6 are prototypes with strong micro-results but not yet production-shaped. Stage 7 is research-backed but not a required dependency. Any rollout should pick stages independently; nothing here requires adopting the whole AOA stack or migrating the production memory store.

### 8.4 Long-term vision [P/Vision]

An agent platform where a **small core** handles dialogue, safety and task orchestration; **capabilities are leases** drawn from a registry; **context and memory are brokers** that answer with evidence under budgets; **tasks are durable objects** with contracts and observable state; and **workers run in isolated, role-scoped sandboxes** while the user can still converse with the agent and ask for status. The model is replaceable; long-term knowledge grows in memory engines without forcing the prompt to grow; the platform can add hundreds of skills/tools without imposing context overhead on every call. Whether the memory layer is YantrikDB, a graph DB, or a simple file-based provider is an implementation detail; the interfaces, policies and provenance make it a cognitive layer.

### 8.5 Trade-offs and what AOA does *not* solve

- It does not guarantee factual correctness; across the two blind reviews every arm had at least one grounding-related finding.
- It adds moving parts (leases, brokers, supervisors) that must be observable; complexity can hide bugs (the 10b C_full outlier and the 10c drain timeout).
- Context selection/memory gates can introduce new false negatives (Phases 3/4/10a–c); quality is task- and model-dependent.
- Small-n benchmarks do not prove production savings: list costs ≠ invoices, synthetic fixtures ≠ user data, one model/provider, contamination/caching effects are real.
- It does not replace Hermes's core; it proposes how Hermes could extend the same seams.

---

## 9. Publication path and upstream anchors (published 17 December 2026)

**Published route.** Hermes's GitHub Discussions are disabled, so the publication is a **standalone public AOA research repository** — **https://github.com/Huy3ko/hermes-aoa-research** — containing this study, the compact contribution for issue #33002, the review response, independent reviews and the sanitized publication selection (scripts, tasks, fixtures and selected result JSON). A **summary contribution is posted as a comment to the existing Hermes issue https://github.com/NousResearch/hermes-agent/issues/33002 (*Context diagnostics and lazy loading*)**; no new issue or Discussion was created.

The 11 related open Hermes issues supplied by the owner's upstream research are integrated thematically in §2.6 and inline at the relevant sections (*Context diagnostics and lazy loading* #33002, *Prompt and cache metrics* #168756, *On-demand skill catalog* #96455, *Window-aware tool deferral* #158051, *Declarative context-scope contract* #104064, *Slim/tiered tool schemas* #57044, *Progressive disclosure memory architecture* #59576, *Lean child agents* #159364, *Background task supervisor* #59060, *Request-only recall and revocation* #169251, *Memory-provider tool deferral* #110341). Per the owner, ChatGPT checked all eleven issue contents and their thematic assignments; the lab did not re-read the issue bodies. They are cited as related problem spaces; **no claim is made** that these issues propose AOA, that our mechanisms are their proposed solution, or that maintainers agree with or have confirmed any part of this work.

**Related work positioning.** AOA is a combination of known architectural patterns (progressive skill disclosure, deferred/tool-search loading, context selection/compaction, tiered working memory, durable task supervisors, capability-based security, deterministic status alongside generative interaction), not the invention of those primitives. What is specific here is the measured combination, concrete lifecycle prototypes (capability lease, memory policy), negative findings (N3/N3b, delegation cost, keyword rubrics) and the pre-registered adversarial review methodology; §2.5 and §2.6 make that separation explicit.

---

## 10. Limitations, uncertainties and reproducibility [I/M]

**Scope.** All numbers come from one host, one model family (`deepseek-v4.1-flash` via `opencode-go`), synthetic fixtures and a lab copy of Hermes Agent v1.0.2 (`750c82d8`). Costs are provider list estimates, not invoices; billing and plan allowances can differ. Generalisation to other models, providers, languages, workloads or production traffic is not established.

**Scored sample size.** Across the two validation phases there were **117 scored runs/turns** (69 Phase-10b runs + 48 scored Phase-10c turns; 3 gap runs excluded). **Small n.** Many cells are n=1 (Phase 5 most classes; Phase 10a ablation). Repeated cells: Phase 1 n=3/variant; Phase 2 n=12/arm; Phase 3 n=3/cell; Phase 6 some n=3; Phase 9 n=13/arm; Phase 10a ablation n=3/arm, extended n=14/arm; Phase 10b n=23/arm; Phase 10c 16 scored turns/arm. Blind reviews have n=4 per arm, 0–8 ordinal scores with ceiling effects (8/12 at 8 in 10b, 9/12 in 10c); we report raw totals and treat them as spot checks, not precision estimates. Outliers are reported, not removed (the 10b C_full outlier is included in the mean and also shown excluded; the 3 gap runs in 10c are excluded from the 48 scored turns while all 51 runs are counted in sample accounting).

**Unmeasured and open.** Production integration, messaging/desktop channels, real user traffic, long-session context selection under pressure (10c sessions never pruned context: 17 messages were identical across arms at the inspected turn), multi-agent concurrency at scale, production memory-store changes and rollback, billing truth, long-term memory personalisation, cross-language recall in this lab, a second memory provider through the same policy, and a production gateway restart. The 10c gateway rollback drilled an isolated lab gateway on the host network, not a sandboxed production-like service; its drain timeout (14.2 s) can interrupt in-flight work, and the baseline became ready about 22 s after the flip.

**Reproducibility is limited by design.** The full research archive (raw result JSON, provider request captures, scripts, fixtures, snapshots, helper reviews) is private, contains personal identifiers and internal paths, and is not part of the publication. A **separate publication selection** accompanies this study with sanitized scripts, task/fixture definitions, selected aggregate and per-run result JSON without private identifiers or credentials, plus checksums. Reproducibility is reproducible-with-configuration only: a full rerun needs a Hermes lab profile, the named model/provider and the reader's own credentials, which are not included; aggregate tables can be inspected directly from the JSON in the selection. Appendix B describes scope and verification.

**Post-freeze notes.** Two items were added after the research freeze as dated notes without re-running experiments: (a) Confidentiality Inheritance (Issue #441), reported by Minka as a real engine-level requirement (§3.6, §8.3) — it changes the design requirement but was not independently reproduced here; (b) upstream issue linkage and publication format remain future work.

---

## 11. Archive and data availability

Three artefacts must not be confused:

1. **This revised study**, the **compact GitHub Discussion draft**, and the **point-by-point review response** — the public-facing documents.
2. **The publication selection** (`AOA-publication-selection-20261217`) — the separate, sanitized selection of reproducible artefacts: sanitized scripts, task/fixture definitions, configuration fragments, phase-level aggregate and per-run result JSON, blind-review aggregates, and checksums. It contains no personal identifiers, internal namespaces or paths, credentials or raw provider captures. It is selected for publication; it does not include the full raw archive.
3. **The original full research archive** (`AOA-RESEARCH-ARCHIVE-20261217.zip`, frozen 17 Dec 2026) — complete internal record (raw captures, internal reports, snapshots, helper reviews, references). It is preserved unchanged for the project owner and independent audit, **must not be published**: it contains personal identifiers, internal paths/namespaces and raw provider context. Its manifests and checksums are documented in the frozen record; it stays outside the publication selection.

The selection README states contents, sanitization, what was excluded and how to verify it (`sha256sum -c MANIFEST.sha256`). The private archive stays under the owner's control; any publication requires the owner's separate decision and upstream research pass.

---

## Appendix A — Evidence map (phase-level, without internal paths)

| Topic | Evidence base |
|---|---|
| Charter, target architecture, mechanisms and external research | AOA charter and target-architecture documents; external research review; Hermes mechanism recon notes (private archive) |
| Phase 0–2 baselines, prompt decomposition, variants and lease | Phase 0–2 lab reports; provider capture usage records and result JSON |
| Phase 3–4 context selection and memory policy | Phase 3/4 lab reports; matrix result JSON; probe and direct-memory measurements |
| Phase 5 delegation and typed handoff | Phase 5 report, child-AOA and contract/handoff reports; negative-cost results |
| Phase 6 ablation and consolidation | Phase 6 ablation report and result JSON |
| Phase 7–8 interaction runtime, security boundaries, LLM interaction path | Phase 7 and 8 reports, run-durability addendum, protocols; result JSON |
| Phase 9 Nanolize four-way comparison | Phase 9 report; Nanolize audit brief and helper audit; N3 semantic reviews |
| Phase 10a–c extended validation, blinding and rollback | Phase 10a/b/c reports and pre-registered protocols; blind-review summaries; rollback and outlier result JSON; helper reviews |
| YantrikDB/memory-adapter context | Memory-evaluation reports, Muse adapter review/acceptance records, issue-report notes (private archive; Issue #441 referred to by Minka) |
| Independent reviews and corrections | Helper review and blind-review documents at every phase; Minka's earlier and final reviews; review-response document |
| Logs and snapshots | Append-only research log, version log, project state and frozen snapshot manifests (private archive; publication selection includes only sanitized excerpts) |


## Appendix B — Reproducibility scope and safe verification (publication selection)

The publication selection is a sanitized subset, not a turnkey rerun of the private lab. It contains: this study and the discussion draft; task/fixture definitions with the lab root rewritten to a placeholder; sanitized scripts; phase-level summary JSON and selected per-run result records (no raw provider request captures); and `MANIFEST.sha256`.

What a reader can verify without private data or credentials:
- checksums: `sha256sum -c MANIFEST.sha256`;
- every table percentage in Sections 6–10 can be recomputed from the included `results/` summary JSON;
- task texts, rubrics and fixture contents allow inspection of the synthetic test material and scoring rules.

What requires a separate lab installation (not included): rerunning a phase needs a Hermes Agent lab profile, the model and provider endpoint with the reader's own credentials, the frozen profile configuration and sandbox resources. No credentials, personal identifiers, internal namespaces or raw private captures are shipped. Because the raw archive remains private, results are reproducible in the sense of transparent aggregate/per-run records and code, not as independent end-to-end re-execution from the publication alone.

---

*Published 17 December 2026. Revised after independent review by Minka and a final helper re-review. Repository: https://github.com/Huy3ko/hermes-aoa-research (MIT). Private full research archive: preserved unchanged, not published.*
