# Shared project brief and combined judge: design (Member 1, 29 Nov)

Two additions after the eleven sprints. Both reuse parts that already existed but were unused: the versioned context store, `context_refs` in every assignment, the `context.request` message, and `LLMClient.classify`.

## Part A: shared project brief (commits 18–22)

### Problem (found 29 Nov)

Agents only receive what planning wrote for their step (objective, acceptance criteria, `requirement_ids`) plus the results of their dependencies.

| Agent | Sees from the documents today |
|---|---|
| coding | at most 8 requirements cut to 200 characters, and at most 3 constraints, only of kind `technology`/`format` |
| testing | nothing; only planning's acceptance criteria |
| docgen, review | the requirement set |

Submission guidelines (constraints of kind `process`, `resource`, `other`), the deliverables and the marking criteria never reach coding or testing. If planning words a criterion badly, nothing downstream sees the original.

### Design

1. **`ProjectBrief`** (new contract in `core/contracts/domain.py`, additive). It is built from the latest `requirement-set` by `hmap.core.brief.build_brief` and holds:
   - every requirement in full, with its folder and source quote
   - constraints of every kind
   - deliverables and evaluation criteria
   - open questions
   - **submission guidelines**: the constraints of kind `format`/`process`/`resource`, plus each deliverable with its format
2. **The Manager pins it** (`manager/brief.py`, `BriefKeeper`).
   - On every assignment, the keeper finds the project's newest `requirement-set`.
   - When that set changed, it writes the next brief version to the context store: `CTX-brief-<project>@n`, deterministic id, change summary `requirements <id>@<v>`.
   - It adds the `ContextRef` to `TaskAssign.context_refs`.
   - No requirement set yet (the extract and plan steps) means no brief, and nothing changes.
3. **Agents read it** through `AgentContext.brief()` and `AgentContext.brief_slice()`.
   - The slice holds the step's requirements in full, all guidelines, the deliverables, and the step's criteria.
   - A worker in a separate process whose context store cannot see the Manager's builds the same brief from the requirement set artifact (same function, same result).
   - `make_contexts` now uses the Postgres store when `HMAP_STORE=postgres`.
   - Coding: its prompt context comes from the slice; caps are characters, not item counts.
   - Testing: the requirement text joins planning's criteria when tests are generated, so tests check what the document asks.
4. **`ctx.ask(question, selectors)`** (the `context.request` message).
   - It is answered at once from the pinned brief: `R7`, `C2`, `D1`, `E1`, `guidelines`, `deliverables`, or `page:N` (a page of the document model).
   - It also sends `context.request` to the Manager, which records a `context.requested` event on the task timeline.
   - The answer comes from the same pinned version the Manager handed out, so the agent and the Manager can never disagree.
5. **Rebase** (`is_stale`).
   - Before a handler starts, the worker checks every pinned ref.
   - If a newer brief exists (requirements were re-extracted or edited), the execution ends with `MISSING_CONTEXT`, `retryable=true`, "brief changed CTX@1 → @2".
   - The Manager's normal retry reassigns it, and the new assignment pins the newest brief.
   - A brief that changes while the handler runs only adds an evidence note, so finished work is not thrown away.

### Notes from building it

- **Replay stays valid.** The brief goes to the model as the gateway *preamble*, which is sent on live calls but is not part of the replay cache key. Every recorded run (`make demo-replay`, the GUI tests, the unit tests) still replays unchanged.
- **Rebase uses `retry.request`, not an error.** `MISSING_CONTEXT` would block the task for a human. A stale brief instead makes the worker send the existing `retry.request`, and the Manager's normal retry reassigns the task with the newest brief.
- **Brief size is capped.** The preamble holds at most 2,000 characters (about 500 tokens) per call, to stay inside Groq's 8K tokens/min. Anything cut is named, and the agent can fetch it with `ctx.ask`.

## Part B: combined judge (commits 23–27)

### Problem

Every judge call goes to Groq (Qwen 3.8 27B). The final review alone uses up to 40 calls per project, with three samples per item. Groq's free limits are per organisation and per model (about 30 requests/min, 1,000 requests/day, 8K tokens/min).

Perplexity Decider (free on OpenRouter, Decisions API) answers typed questions with probabilities, in about 1 s. On our hard critique set it caught 12/12 with 0 false alarms, and pointed at the right part 62.5 % of the time. It writes no explanations.

### Design

- **Provider.** `openrouter` joins the cloud providers: `HMAP_OPENROUTER_API_KEYS`, its own key pool and cool-downs. Its chat models can be used in any route (`openrouter:<model>`).
- **`DeciderClient`** (`core/llm/decider.py`). The question types map as `bool`→`noul`, `choice`→`choice`, `score`→`score`; answers come back as `ClassifyAnswer` with probabilities. `Gateway.decide()` adds:
  - record/replay caching (role `decide`)
  - fake mode
  - no cloud for local-only projects
  - `None` when there are no keys or every key is cooling, so the caller always has a fallback
- **`core/judging.screen()`**, the shared first stage. It asks the Decider two questions:
  - `issue` (noul): is there a problem?
  - `where` (choice over `PART_1..n` plus `MISSING`)

  Then:
  - The parts are asked in both orders, and the probabilities are averaged, which is the same order-bias control as the existing judge.
  - p(issue) ≤ 1 − `HMAP_DECIDER_CONFIDENCE` (0.7) gives **clear**.
  - p(issue) ≥ 0.7 gives **issue**, with the picked part. A second part is added when its probability is ≥ `HMAP_DECIDER_SECOND_PART` (0.25).
  - Anything in between, or no Decider, gives **unsure**.
- **Review judge (M10)**, with `HMAP_JUDGE_MODE=combined`:
  - **clear**: PASS from the Decider, and no Groq call.
  - **issue**: one Qwen call that sees the requirement and only the picked evidence lines (all lines for `MISSING`), and must explain. If Qwen agrees, its verdict and explanation are used. If it disagrees, the normal 3-vote path runs. If that still disagrees with the Decider, the item is PARTIAL "judges disagree".
  - **unsure**: today's path, unchanged.
  - Rubric levels stay on Qwen.
- **Defaults.** The combined judge was to become the default only if the evaluation (commit 27) showed it at least as accurate with at least 40 % fewer Groq tokens. It did, in the "Decider rules" setup, and it is now the default (see *Decision* below).

### Turning it on

```bash
# .env (keys only ever here); combined is the default, single switches it off
HMAP_OPENROUTER_API_KEYS=...           # comma-separated
HMAP_JUDGE_MODE=combined
```

The review trace (`rtr-<task>`) records `judge_mode`, `decider_calls`, and `decider_decided` (items settled with no Groq call). Each vote says who cast it (`by: judge | decider`).

### Evaluation

```bash
cd backend
uv run python -m tests.review.eval.judge_compare --mode record   # live models, answers recorded
uv run python -m tests.review.eval.judge_compare                 # replay
```

Both judges decide all 36 human-labelled calibration items. The result goes to `samples/review/eval_results/judge_compare.json`, together with the recommendation the rule gives.

Results, 29 Nov, live (Groq `qwen3.8-27b` + Decider v1.3):

| Run | Accuracy | Kappa | FAIL→PASS | Groq calls | Groq tokens | Rule says |
|---|---|---|---|---|---|---|
| single (current) | **83.3 %** | 0.75 | 0 | 99 | 54,180 | — |
| combined v1: Qwen saw only the flagged lines | 69.4 % | 0.53 | 0 | 26 | 13,885 (−74 %) | single |
| combined v2: all lines, flagged ones marked `[CHECK]` | 77.8 % | 0.66 | 0 | 29 | 17,661 (−67 %) | single |

- The Decider's "clearly met" calls were all right: 9 items were settled with no Groq call.
- Every remaining loss is a "partly met" item called FAIL after the single focused call: C06, C17, C31 in v2.
- **Result at that stage:** the default stayed `single`. v1 is kept as `judge_compare_v1_hidden_lines.json`.

Decider question styles, 29 Nov, live (`HMAP_DECIDER_STYLE`; all lines shown with `[CHECK]` marks). The file is `judge_compare_styles.json`:

| Judge | Accuracy | Kappa | FAIL→PASS | Groq calls | Groq tokens | Decider calls / tokens (free) | Settled by the Decider alone |
|---|---|---|---|---|---|---|---|
| single (current) | **83.3 %** | 0.75 | 0 | 99 | 54,180 | 0 / 0 | 0 |
| combined, yes/no | 77.8 % | 0.66 | 0 | 29 | 17,661 (−67 %) | 47 / 11,487 | 9 |
| combined, three-way (met / partly / not) | 80.6 % | 0.71 | 0 | 35 | 20,819 (−62 %) | 47 / 12,333 | 7 |
| combined, 0–4 score | 77.8 % | 0.67 | 0 | 44 | 25,773 (−52 %) | 47 / 12,192 | 3 |

- Three-way is closest to single: 29 of 36 items right against 30.
- It fixed the "partly met called FAIL" items (5 → 1). But the rule "Decider and Qwen disagree → PARTIAL" now turns 2 real FAILs (C26, C33) into PARTIAL.
- The score style is less sure that items are fully met, so it settles fewer items alone and costs more Groq calls.
- No style ever let a FAIL item pass.
- **Result at that stage:** the default stayed `single`, missing the rule by one item.

**Tie-break call, tried and reverted (29 Nov, `judge_compare_tiebreak.json`).** When Qwen and the Decider disagree between PARTIAL and FAIL, a second Qwen call with the evidence reversed was made to break the tie. It was worse:

| Style | Accuracy | Groq tokens |
|---|---|---|
| three-way | 80.6 % → 75.0 % | 20,819 → 24,418 |
| 0–4 score | 77.8 % → 72.2 % | 25,773 → 29,372 |

The second Qwen call repeated the first one's FAIL, and on those items the Decider's "partly" was the right answer. The disagreement rule is back to PARTIAL.

**"The judge explains, the Decider rules" (29 Nov, `judge_compare.json`).** These are the final numbers. They were scored against Member 10's original recorded answers, which were restored after the first run had re-recorded 68 of them. The earlier tables come from that first run; their token counts differ by up to 3 %, and their accuracies are the same.

- When the screen finds an issue, Qwen writes one explanation.
- The Decider then reads that explanation next to the evidence. It is told the explanation is a claim to check, and it reads the evidence in both orders.
- The Decider gives the final MET / PARTLY / NOT verdict. Qwen's text stays as the explanation the user sees.
- An issue both models found is never ruled a PASS.
- This needs no new Groq calls, only Decider calls.

| Judge | Accuracy | Kappa | FAIL→PASS | Groq calls | Groq tokens | Decider calls / tokens (free) |
|---|---|---|---|---|---|---|
| single | 83.3 % | 0.749 | 0 | 99 | 52,467 | 0 / 0 |
| **combined, yes/no screen + Decider rules (default)** | **83.3 %** | **0.751** | 0 | 29 | **17,701 (−66 %)** | 77 / 19,561 |
| combined, three-way + Decider rules | 80.6 % | 0.710 | 0 | 35 | 20,863 (−60 %) | 77 / 20,407 |
| combined, 0–4 score + Decider rules | 77.8 % | 0.669 | 0 | 44 | 25,143 (−52 %) | 80 / 21,144 |

- The yes/no screen with the Decider ruling **meets the rule**: it is as accurate as single, lets no FAIL pass, and uses 66 % fewer Groq tokens.
- It is now the combined judge's default setup (`HMAP_DECIDER_STYLE=binary`, `HMAP_DECIDER_FINAL=decider`).
- **Caution:** seven combined variants were tried on the same 36 items. The winner ties single exactly, so part of the result may be luck in picking it. Before switching `HMAP_JUDGE_MODE` to `combined`, confirm it on items it was not chosen on: new labelled items, or the hard critique set.
- **Decision (Member 1, 29 Nov):** `HMAP_JUDGE_MODE=combined` is the default, with the yes/no screen and the Decider ruling. Re-check it on new labelled items when they exist; `HMAP_JUDGE_MODE=single` switches back.
- **Decider budget:** a review makes up to 4 Decider calls per judged item. OpenRouter's free tier allows about 50 requests per account per day. When the Decider is refused, the judge falls back to the normal Qwen votes, so a review never fails; it only saves less.

## Commits

You stage whole files, so the commits are grouped by file set:

| # | Commit | Files |
|---|---|---|
| 18 | Contracts: ProjectBrief, the brief builder and `context.requested` | `core/contracts/*`, `core/brief.py`, snapshots |
| 19 | Manager: pin the project brief; record context requests | `manager/brief.py`, `manager/manager.py`, `core/runtime/host.py` |
| 20 | Agents: read the brief and ask for context; coding and testing use it | `core/runtime/base.py`, coding and testing agents |
| 21 | Runtime: send `context.request`; rebase on a stale brief | `core/runtime/worker.py` |
| 22 | Docs: design of the shared brief and the combined judge | this file, `README.md` |
| 23 | Config: OpenRouter keys and the judge settings | `core/config.py`, `.env.example`, the generated configuration reference |
| 24 | LLM: OpenRouter as a cloud provider | `core/llm/cloud.py` |
| 25 | LLM: Decider client with replay and the key pool | `core/llm/decider.py`, `gateway.py`, `base.py`, `classify.py` |
| 26 | Review: combined judge (Decider finds, Qwen explains) | `core/judging.py`, `agents/review/*` |
| 27 | Eval: single vs combined judge | `tests/review/eval/judge_compare.py`, the results in `samples/review/eval_results/judge_compare*.json`, 250 recorded answers |

## Not changed

- Message schema: still 1.x; all additions are optional fields, a new event type and a new contract.
- No key ever appears in a file, log, trace or cache record (the Decider logs the key fingerprint only).
- Unit tests and CI stay on `fake`/`replay`.
