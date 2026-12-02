# 2. Sprint details: class and sequence diagram for each sprint

Eleven sprints, one per member, run one after another. Each sprint replaced one stub agent with a real one, as a
plug-in on the core built in Sprint 1. The full sprint specifications are in `docs/sprints/`; each member's
design, plan and evaluation are in `docs/members/<n>/`.

The diagrams show the **main classes only** (names as in the code under `backend/src/hmap/`). Every agent extends
`BaseAgent` and implements `handle(task, ctx) -> TaskResult`; the Manager delivers a `TaskAssign` message over the
bus and receives the result. A whole-system class diagram is in `docs/members/1/uml/`.

| Sprint | Member | Module | Folder | Output contract |
|---|---|---|---|---|
| 1 | 1 | Communication layer, Manager, platform | `core/`, `manager/`, `api/`, `services/` | events, task states |
| 2 | 2 | Document intelligence | `agents/doc_intel/` | `RequirementSet` |
| 3 | 3 | Planning and task decomposition | `agents/planning/` | `TaskGraph` |
| 4 | 4 | Self-reflection and refinement (+ observability) | `agents/refine/`, `obs/` | `RefinementTrace` |
| 5 | 5 | Autonomous research | `agents/research/` | `ResearchReport` |
| 6 | 6 | Research verification (+ security) | `agents/verify/` | `VerificationReport` |
| 7 | split (8, 2, 4, 3, 1) | Autonomous coding | `agents/coding/` | `CodeChangeSet` |
| 8 | 8 | Testing and execution | `agents/testing/` | `TestReport` |
| 9 | 9 | Technical documentation | `agents/docgen/` | `DocBundle` |
| 10 | 10 | Final review and recovery | `agents/review/` | `ReviewReport` |
| 11 | 11 | Local LLMs, fine-tuning, model routing | `agents/models/` | route decisions, benchmarks |

---

## Sprint 1 – Communication layer, Manager and platform skeleton (Member 1)

**Goal:** the core every agent plugs into: a message bus (RabbitMQ), a Manager that owns project and task state,
persistent storage with an outbox, an agent runtime, an LLM gateway and the API + dashboard skeleton.

```mermaid
classDiagram
  class Manager {
    +create_project()
    +start_run()
    +submit_graph()
    +approve()
    +create_task()
    +cancel_task()
    +stop_project()
    +resume_review()
    +emit(event)
    +handle_message()
    +tick()
  }
  class TaskStore {
    <<interface>>
  }
  class InMemoryTaskStore
  class BriefKeeper {
    +pin()
  }
  class Bus {
    <<interface>>
    +send_command()
    +publish_event()
    +consume_commands()
    +subscribe_events()
    +dead_letters()
    +queue_depths()
  }
  class RabbitBus
  class InMemoryBus
  class OutboxStore {
    <<interface>>
  }
  class PostgresOutboxStore
  class Registry {
    <<interface>>
  }
  class PostgresRegistry
  class AgentHost
  class BaseAgent {
    <<abstract>>
    +handle(task, ctx) TaskResult
  }
  class AgentContext
  class Gateway {
    +generate()
    +embed()
    +classify()
  }
  class AccountService
  TaskStore <|.. InMemoryTaskStore
  Bus <|.. RabbitBus
  Bus <|.. InMemoryBus
  OutboxStore <|.. PostgresOutboxStore
  Registry <|.. PostgresRegistry
  Manager --> TaskStore
  Manager --> Bus
  Manager --> Registry
  Manager --> BriefKeeper
  RabbitBus --> OutboxStore
  AgentHost --> BaseAgent : runs
  BaseAgent ..> AgentContext : uses
  AgentContext --> Gateway
```

```mermaid
sequenceDiagram
  actor U as User
  participant API
  participant M as Manager
  participant DB as Postgres (store + outbox)
  participant B as RabbitMQ bus
  participant A as Agent (AgentHost)
  U->>API: POST /api/projects (goal / files)
  API->>M: create_project(), start_run()
  M->>DB: save project + first task, outbox row
  M->>B: TaskAssign (capability queue)
  B->>A: deliver TaskAssign
  A->>A: handle(task, ctx)
  A->>B: TaskResult
  B->>M: handle_message(result)
  M->>DB: task COMPLETED, artifact refs
  M->>B: publish task.completed
  B-->>API: event stream
  API-->>U: live update (WebSocket)
```

## Sprint 2 – Document intelligence (Member 2)

**Goal:** turn uploaded PDF / DOCX / scanned documents into a validated, traceable `RequirementSet`.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class DocIntelAgent {
    +handle(task, ctx) TaskResult
  }
  class DocumentModel {
    blocks
    tables
    pages
  }
  class SourceDocument
  class Block
  class OcrEngine
  class Chunk
  class Candidate
  class PipelineResult
  class RequirementSet {
    requirements
    constraints
    deliverables
    evaluation_criteria
  }
  class Requirement
  class SourceRef
  BaseAgent <|-- DocIntelAgent
  DocIntelAgent ..> DocumentModel : loads
  DocumentModel *-- Block
  DocumentModel --> SourceDocument
  DocIntelAgent ..> OcrEngine : scanned pages
  DocIntelAgent ..> Chunk : splits into
  Chunk ..> Candidate : extracted (rules + LLM)
  DocIntelAgent ..> PipelineResult
  PipelineResult --> RequirementSet
  RequirementSet *-- Requirement
  Requirement --> SourceRef : traced to
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant D as DocIntelAgent
  participant L as Loaders / OCR
  participant G as Gateway (LLM)
  participant S as Artifact store
  M->>D: TaskAssign(document.extract)
  D->>S: read uploaded files
  D->>L: load PDF / DOCX / image → DocumentModel
  loop each chunk
    D->>G: extract requirements (structured)
    G-->>D: candidates
  end
  D->>D: merge, validate, link to source
  D->>S: save RequirementSet
  D-->>M: TaskResult(RequirementSet ref)
  M->>M: emit project.requirements_ready
```

## Sprint 3 – Planning and task decomposition (Member 3)

**Goal:** turn the `RequirementSet` into a validated task graph (DAG) with dependencies, acceptance criteria and a
requirement↔task coverage matrix, behind a human approval gate.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class PlanningAgent {
    +handle(task, ctx) TaskResult
  }
  class DraftPlan
  class DraftStep
  class WorkingPlan
  class IdAllocator
  class CoverageReport
  class PlanReport
  class Schedule
  class TaskGraph {
    tasks
    edges
    roadmap
  }
  class PlanTask {
    capability
    depends_on
    acceptance_criteria
  }
  class Roadmap
  BaseAgent <|-- PlanningAgent
  PlanningAgent ..> DraftPlan : LLM decomposition
  DraftPlan *-- DraftStep
  PlanningAgent ..> WorkingPlan
  WorkingPlan --> IdAllocator
  PlanningAgent ..> CoverageReport : req ↔ task
  PlanningAgent ..> PlanReport : validation
  PlanningAgent ..> Schedule
  PlanningAgent ..> TaskGraph : produces
  TaskGraph *-- PlanTask
  TaskGraph --> Roadmap
```

```mermaid
sequenceDiagram
  actor U as User
  participant M as Manager
  participant P as PlanningAgent
  participant G as Gateway (LLM)
  M->>P: TaskAssign(plan.generate, RequirementSet)
  P->>G: decompose into steps
  G-->>P: DraftPlan
  P->>P: dependencies, validation, coverage matrix
  P-->>M: TaskResult(TaskGraph)
  M->>M: submit_graph() → AWAITING_APPROVAL
  M-->>U: approval.requested
  U->>M: approve()
  M->>M: mark first tasks READY and assign them
```

## Sprint 4 – Self-reflection and iterative refinement (Member 4)

**Goal:** a reusable library any agent wraps around its output: produce → critique → classify issues → revise →
decide to stop (Self-Refine and Reflexion), plus observability (traces, metrics).

```mermaid
classDiagram
  class Refiner {
    +run()
  }
  class CompositeCritic
  class ProgrammaticCritic
  class LLMRubricCritic
  class Rubric
  class Criterion
  class StopPolicy {
    <<interface>>
  }
  class TraceRecorder
  class RefineRun
  class IterationRecord
  class RefineAgent {
    +handle(task, ctx) TaskResult
  }
  class BaseAgent
  <<abstract>> BaseAgent
  Refiner --> CompositeCritic
  CompositeCritic o-- ProgrammaticCritic
  CompositeCritic o-- LLMRubricCritic
  LLMRubricCritic --> Rubric
  Rubric *-- Criterion
  Refiner --> StopPolicy
  Refiner --> TraceRecorder
  TraceRecorder ..> RefineRun
  RefineRun *-- IterationRecord
  BaseAgent <|-- RefineAgent
  RefineAgent --> Refiner
```

```mermaid
sequenceDiagram
  participant A as Any agent
  participant R as Refiner
  participant C as CompositeCritic
  participant G as Gateway (LLM)
  participant S as StopPolicy
  A->>R: run(draft, rubric)
  loop until stop
    R->>C: critique(draft)
    C->>C: programmatic checks
    C->>G: rubric critique
    G-->>C: issues + scores
    C-->>R: Critique
    R->>S: should stop?
    alt continue
      R->>G: revise(draft, issues)
      G-->>R: new draft
    end
  end
  R-->>A: best draft + RefinementTrace
```

## Sprint 5 – Autonomous research (Member 5)

**Goal:** plan research questions, search, select sources, extract quote-level evidence and write a cited report.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class ResearchAgent {
    +handle(task, ctx) TaskResult
  }
  class PlanAnswer
  class DraftSubQuestion
  class SearchProvider {
    <<interface>>
  }
  class WikipediaProvider
  class ArxivProvider
  class DuckDuckGoProvider
  class Fetcher
  class FetchResult
  class HybridIndex
  class ResearchReport {
    claims
    evidence
    sources
  }
  BaseAgent <|-- ResearchAgent
  ResearchAgent ..> PlanAnswer : plan
  PlanAnswer *-- DraftSubQuestion
  ResearchAgent --> SearchProvider
  SearchProvider <|.. WikipediaProvider
  SearchProvider <|.. ArxivProvider
  SearchProvider <|.. DuckDuckGoProvider
  ResearchAgent --> Fetcher
  Fetcher ..> FetchResult
  ResearchAgent --> HybridIndex : BM25 + embeddings
  ResearchAgent ..> ResearchReport : produces
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant R as ResearchAgent
  participant G as Gateway (LLM)
  participant W as Search providers
  participant I as HybridIndex
  M->>R: TaskAssign(research.run, brief)
  R->>G: plan sub-questions
  loop each sub-question
    R->>W: search
    W-->>R: results
    R->>R: fetch + clean pages (injection filter)
    R->>I: index passages
    R->>I: retrieve best passages
    R->>G: extract quoted evidence
  end
  R->>G: synthesize cited report (refined)
  R-->>M: TaskResult(ResearchReport)
```

## Sprint 6 – Research verification (Member 6)

**Goal:** an independent check of every claim in the research report against its evidence; detect unsupported and
conflicting claims and request follow-up research.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class VerifyAgent {
    +handle(task, ctx) TaskResult
  }
  class VerifyDeps
  class Atom
  class Retrieval
  class Quote
  class Judgement
  class AtomCheck
  class ClaimCheck
  class VerificationTrace
  class VerificationReport {
    verdicts
    conflicts
    follow_ups
  }
  BaseAgent <|-- VerifyAgent
  VerifyAgent --> VerifyDeps
  VerifyAgent ..> Atom : splits claims into
  Atom ..> Retrieval : evidence passages
  Retrieval *-- Quote
  VerifyAgent ..> Judgement : entailment (judge)
  AtomCheck --> Judgement
  ClaimCheck *-- AtomCheck
  VerifyAgent ..> VerificationTrace
  VerifyAgent ..> VerificationReport : produces
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant V as VerifyAgent
  participant S as Artifact store
  participant G as Gateway (judge)
  M->>V: TaskAssign(verify.claims, ResearchReport ref)
  V->>S: load report + cached pages
  loop each claim
    V->>V: split into atomic facts
    V->>V: check quote exists in source (hash)
    V->>G: does evidence support the fact?
    G-->>V: supported / contradicted / not enough
  end
  V->>V: compare sources, find conflicts
  V-->>M: TaskResult(VerificationReport)
  opt unsupported claims
    M->>M: create follow-up research task
  end
```

## Sprint 7 – Autonomous coding (assigned to Member 7; built by Members 8, 2, 4, 3 and 1)

**Goal:** understand a repository, locate the relevant files, plan a change, edit, run checks, debug and return a
`CodeChangeSet`. Parts: workspace + runner (M8), repo map + locator + Coding tab (M2), edit applicator + debug loop
+ self-review (M4), agent loop (M3), templates + benchmark + evaluation (M1).

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class CodingAgent {
    +handle(task, ctx) TaskResult
  }
  class CodingLoop {
    +run()
    +scaffold()
    +plan()
    +edit()
    +debug_loop()
    +run_checks()
  }
  class Workspace {
    +read()
    +write()
    +snapshot()
    +restore()
    +hunks()
  }
  class RepoMap
  class FileEntry
  class Located
  class Runner
  class RunResult
  class Checker
  class CodePlan
  class EditRecord
  class CodeChangeSet
  BaseAgent <|-- CodingAgent
  CodingAgent --> CodingLoop
  CodingLoop --> Workspace
  CodingLoop --> RepoMap
  RepoMap *-- FileEntry
  CodingLoop ..> Located : locator (BM25 + embeddings)
  CodingLoop --> Runner : sandboxed commands
  Runner ..> RunResult
  CodingLoop --> Checker
  CodingLoop ..> CodePlan
  CodingLoop ..> EditRecord
  CodingAgent ..> CodeChangeSet : produces
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant C as CodingAgent / CodingLoop
  participant W as Workspace
  participant G as Gateway (coder)
  participant R as Runner (sandbox)
  M->>C: TaskAssign(code.implement, task + criteria)
  C->>W: load project head (or scaffold a template)
  C->>C: repo map + locate files
  C->>G: plan the change
  loop until checks pass or budget used
    C->>G: produce SEARCH/REPLACE edits
    C->>W: apply edits
    C->>R: run checks / tests
    R-->>C: RunResult
  end
  C->>C: self-review (Refiner)
  C->>W: save new head
  C-->>M: TaskResult(CodeChangeSet)
```

## Sprint 8 – Testing and execution (Member 8)

**Goal:** run generated code safely in Docker sandboxes: static analysis, build, unit, integration and security
checks; analyse failures and send actionable feedback back to the coding agent.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class TestingAgent {
    +handle(task, ctx) TaskResult
  }
  class Backend {
    <<interface>>
    +run()
  }
  class DockerBackend
  class LocalBackend
  class Step
  class StepResult
  class StageRecord
  class FailureRecord
  class Mutant
  class MutationResult
  class TestReport {
    stages
    failures
    coverage
  }
  BaseAgent <|-- TestingAgent
  TestingAgent --> Backend
  Backend <|.. DockerBackend
  Backend <|.. LocalBackend
  Backend ..> Step : runs
  Step ..> StepResult
  TestingAgent ..> StageRecord
  TestingAgent ..> FailureRecord : analysis
  TestingAgent ..> Mutant
  Mutant ..> MutationResult
  TestingAgent ..> TestReport : produces
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant T as TestingAgent
  participant D as Docker sandbox
  participant G as Gateway (reasoner)
  participant C as CodingAgent
  M->>T: TaskAssign(test.run, CodeChangeSet)
  T->>D: run ruff, mypy, compile, pytest, bandit (no network)
  D-->>T: step results
  alt failures
    T->>G: analyse failures
    G-->>T: actionable feedback
    T-->>M: TaskResult(TestReport, failed)
    M->>C: code.revise with feedback
  else all passed
    T-->>M: TaskResult(TestReport, passed)
  end
```

## Sprint 9 – Technical documentation (Member 9)

**Goal:** generate README, API, architecture and report documents from the actual code, and check every claim in
them against the code.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class DocAgent {
    +handle(task, ctx) TaskResult
  }
  class RepoBits
  class ModuleFacts
  class Symbol
  class Route
  class Summaries
  class Checker
  class Located
  class DocBundle {
    readme
    api
    architecture
    report
  }
  BaseAgent <|-- DocAgent
  DocAgent ..> RepoBits : inspects code
  RepoBits *-- ModuleFacts
  ModuleFacts *-- Symbol
  ModuleFacts *-- Route
  DocAgent ..> Summaries : LLM summaries
  DocAgent --> Checker : grounding
  Checker ..> Located
  DocAgent ..> DocBundle : produces
```

```mermaid
sequenceDiagram
  participant M as Manager
  participant D as DocAgent
  participant G as Gateway (reasoner)
  participant X as Sandbox
  M->>D: TaskAssign(docs.generate, workspace + TestReport)
  D->>D: inspect code: modules, symbols, routes
  D->>G: summarise modules
  D->>D: write README, API, architecture, report
  D->>X: run documented commands (demo)
  loop each claim
    D->>D: check the claim against the code
    alt not grounded
      D->>G: rewrite or delete the sentence
    end
  end
  D-->>M: TaskResult(DocBundle)
```

## Sprint 10 – Final review and recovery (Member 10)

**Goal:** evaluate the finished work against the original requirements (evidence first, LLM judge second),
classify failures, trace each to the responsible task, and drive bounded revision rounds.

```mermaid
classDiagram
  class BaseAgent
  <<abstract>> BaseAgent
  class ReviewAgent {
    +handle(task, ctx) TaskResult
  }
  class Evidence
  class Item
  class Check
  class Judge
  class JudgeVote
  class FailureRec
  class ReviewRecovery
  class RoundPlan
  class StopDecision
  class ReviewTrace
  class ReviewReport {
    verdict
    items
    failures
  }
  BaseAgent <|-- ReviewAgent
  ReviewAgent ..> Evidence : gathers
  Evidence *-- Item
  ReviewAgent ..> Check : deterministic checks
  ReviewAgent --> Judge
  Judge ..> JudgeVote
  ReviewAgent ..> FailureRec : trace to task
  ReviewRecovery ..> RoundPlan
  ReviewRecovery ..> StopDecision
  ReviewAgent ..> ReviewTrace
  ReviewAgent ..> ReviewReport : produces
```

```mermaid
sequenceDiagram
  actor U as Reviewer
  participant M as Manager
  participant R as ReviewAgent
  participant G as Gateway (judge + Decider)
  participant Rec as ReviewRecovery
  M->>R: TaskAssign(review.final)
  R->>R: collect evidence (tests, verification, docs, code)
  R->>R: deterministic checks per requirement
  R->>G: judge the uncertain items
  R-->>M: TaskResult(ReviewReport)
  alt PASS
    M->>M: project COMPLETED
  else REVISE (rounds left)
    M->>Rec: plan revision round
    Rec-->>M: tasks to redo
    M->>M: re-run those tasks, then review again
  else ESCALATE
    M-->>U: waiting for a decision
    U->>M: accept / override
  end
```

## Sprint 11 – Local LLMs, fine-tuning and model routing (Member 11)

**Goal:** choose which model answers each call: a registry of local and cloud models, a router with a fallback
chain and a decision log, a benchmark harness, a LoRA fine-tune experiment and the Models page.

```mermaid
classDiagram
  class ModelRouter {
    +decide(query) RoutePlan
    +observe()
    +observe_attempt()
    +saturated()
    +snapshot()
  }
  class ModelRegistry
  class ModelRow
  class Backend {
    <<interface>>
  }
  class OllamaBackend
  class OpenAILocalBackend
  class CloudPoolBackend
  class Hardware
  class ModelStore {
    <<interface>>
  }
  class PgModelStore
  class RouteRecord
  class BenchRow
  class Gateway
  class CloudRouter
  class KeyPool {
    +acquire()
    +mark_rate_limited()
    +mark_auth_error()
  }
  ModelRouter --> ModelRegistry
  ModelRegistry *-- ModelRow
  ModelRegistry --> Backend
  Backend <|.. OllamaBackend
  Backend <|.. OpenAILocalBackend
  Backend <|.. CloudPoolBackend
  ModelRouter --> Hardware
  ModelRouter --> ModelStore
  ModelStore <|.. PgModelStore
  ModelStore ..> RouteRecord
  ModelStore ..> BenchRow
  Gateway --> ModelRouter : llm_provider slot
  Gateway --> CloudRouter
  CloudRouter --> KeyPool
```

```mermaid
sequenceDiagram
  participant A as Agent
  participant G as Gateway
  participant R as ModelRouter
  participant C as CloudRouter + KeyPool
  participant L as Local model
  A->>G: generate(role=reasoner, prompt)
  G->>R: decide(role, size, plugin)
  R-->>G: RoutePlan (cloud routes in order, local fallback)
  G->>C: try route 1 (next usable key)
  alt answered
    C-->>G: response
  else 429 / error
    C->>C: cool key down, try next key / route
  else all busy
    G->>L: local fallback
    L-->>G: response
  end
  G->>R: observe(outcome) → decision log
  G-->>A: response
```
