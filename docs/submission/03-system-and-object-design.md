# 3. System design and object design

## 3.1 System design (all sprints combined)

### Architecture style

A **hierarchical multi-agent system** built as a **message-driven, plug-in architecture**:

- One **Manager** owns all project and task state (a state machine) and decides what runs next.
- **Agents** are workers. Each one advertises capabilities (`document.extract`, `plan.generate`, `research.run`,
  `verify.claims`, `code.implement`, `code.revise`, `test.run`, `docs.generate`, `review.final`) and is discovered
  as a plug-in; adding an agent needs no change to the Manager.
- They talk only through a **message bus** (RabbitMQ): commands to capability queues, results back to the Manager,
  events published for the dashboard.
- Large outputs (documents, plans, reports, code workspaces) are stored as versioned **artifacts**; messages carry
  only references.
- Every model call goes through one **LLM gateway** by role; a **model router** picks cloud or local models.

### Subsystems (deployment view)

```mermaid
flowchart TB
  subgraph Browser
    UI[Next.js dashboard<br/>hosted on Vercel]
  end
  subgraph Backend[Backend host]
    API[FastAPI API<br/>auth, projects, uploads, WebSocket events]
    MGR[Manager<br/>state machine, scheduler, outbox]
    AG[Agent host<br/>doc_intel · planning · research · verify<br/>coding · testing · docgen · review · refine]
    GW[LLM gateway + model router + key pool]
    SB[Docker sandbox<br/>no network, resource limits]
  end
  subgraph Infra[Infrastructure]
    MQ[(RabbitMQ)]
    PG[(Postgres + pgvector<br/>state, outbox, accounts, artifacts index)]
    FS[(Artifact files)]
  end
  subgraph External
    CLOUD[Cloud LLMs<br/>Groq · Gemini · OpenRouter]
    WEB[Web sources<br/>Wikipedia · arXiv · DuckDuckGo]
    LOCAL[Local LLM<br/>Ollama, optional]
  end
  UI -- HTTPS / WSS --> API
  API --> MGR
  MGR <--> MQ
  AG <--> MQ
  MGR --> PG
  API --> PG
  AG --> FS
  AG --> GW
  AG --> SB
  GW --> CLOUD
  GW --> LOCAL
  AG --> WEB
```

### Pipeline of a project

```mermaid
flowchart LR
  A[Brief / documents] --> B[Document intelligence<br/>RequirementSet]
  B --> C[Planning<br/>TaskGraph]
  C --> D{User approves?}
  D -- yes --> E[Research → Verification]
  D -- yes --> F[Coding ⇄ Testing]
  E --> G[Documentation]
  F --> G
  G --> H[Final review]
  H -- PASS --> I[COMPLETED + submission zip]
  H -- REVISE --> F
  H -- ESCALATE --> J[Human decision]
```

### Key design decisions

| Decision | Reason |
|---|---|
| Message bus instead of direct calls | Agents run, crash and restart independently; RabbitMQ gives retries, dead-letter queues and back-pressure. |
| Manager owns all state; agents are stateless | One place decides; any agent instance can take any task; easy recovery after crashes. |
| Transactional outbox and inbox | A state change and the message it causes are saved together, so nothing is lost or done twice after a restart. |
| Plug-in discovery by capability | Eleven members built agents in sequence without editing each other's code (`ownership.toml`). |
| Typed contracts (Pydantic → JSON Schema) | Every hand-over between agents is validated; contract tests catch breaking changes. |
| Artifacts by reference | Messages stay small; outputs are versioned and traceable. |
| LLM roles, not model names | Agents ask for `reasoner`, `coder`, `judge`…; models can change without touching agent code. |
| Cloud-first with local fallback, key pool | Free-tier keys are rate-limited; the platform keeps working with no keys. |
| Fake / replay LLM modes | All tests run offline and repeatably. |
| Human approval gate | The user controls the plan before any work (and cost) starts. |

## 3.2 Object design

### 3.2.1 Main interfaces and their implementations

| Interface (abstract) | Responsibility | Implementations | Pattern |
|---|---|---|---|
| `BaseAgent` | `handle(task, ctx) -> TaskResult` for one capability | `DocIntelAgent`, `PlanningAgent`, `RefineAgent`, `ResearchAgent`, `VerifyAgent`, `CodingAgent`, `TestingAgent`, `DocAgent`, `ReviewAgent`, `StubAgent` | Template method, plug-in |
| Bus | send commands, publish events, consume, dead letters | `RabbitBus`, `InMemoryBus` | Adapter |
| `TaskStore` | persistent project/task/execution state | `PostgresTaskStore`, `InMemoryTaskStore` | Repository |
| `OutboxStore` / `InboxStore` | exactly-once effects across restarts | `PostgresOutboxStore`, `PostgresInboxStore`, `InMemoryInboxStore` | Transactional outbox |
| `Registry` | agent records, leases, heartbeats | `PostgresRegistry`, `InMemoryRegistry` | Repository |
| `AccountStore` | users, sessions, password resets | `PostgresAccountStore`, `InMemoryAccountStore` | Repository |
| `ChatProvider` / `LocalProvider` | one model call | `OllamaProvider`, `OpenAICompatProvider`, `DisabledLocalProvider`, `FakeLLM` | Strategy |
| `StopPolicy` | when refinement stops | budget / no-improvement / quality policies | Strategy |
| `SearchProvider` | web search | `WikipediaProvider`, `ArxivProvider`, `DuckDuckGoProvider`, `LocalProvider` | Strategy |
| Sandbox `Backend` | run generated code | `DockerBackend`, `LocalBackend` | Strategy |
| `ModelStore` | model registry and decision log | `PgModelStore`, `MemoryModelStore` | Repository |
| Model `Backend` | local/cloud serving health | `OllamaBackend`, `OpenAILocalBackend`, `CloudPoolBackend` | Adapter |

### 3.2.2 Core classes

**`Manager`** (`manager/manager.py`), the controller of the whole system.
- *State:* task store, bus, registry, brief keeper, hook dispatcher.
- *Operations:* `create_project`, `start_run`, `submit_graph`, `approve`, `create_task`, `cancel_task`,
  `stop_project`, `resume_review`, `replay_dead_letter`, `emit`, `handle_message`, `tick`.
- *Invariants:* a task moves only along allowed state transitions; a task is assigned only when all its
  dependencies are COMPLETED; a dependency must belong to the same project; every state change and its outgoing
  message are written in one transaction (outbox).

**`BaseAgent` / `AgentHost` / `AgentContext`** (`core/runtime/`)
- `AgentHost` registers the agent, keeps its lease alive with heartbeats and delivers tasks.
- `AgentContext` gives the agent what it may use: LLM gateway (`ctx.llm`), artifact store, project brief, progress
  reporting, cancellation.
- `BaseAgent.handle()` is the only method an agent must implement.

**`Gateway`** (`core/llm/gateway.py`)
- *Operations:* `generate`, `embed`, `classify`, `decide`, `read_images`; `for_plugin(name)` returns a gateway bound to
  one agent.
- Modes: `fake` (scripted), `replay` (recorded answers), `live`, `record`. Uses `CloudRouter` → `KeyPool` and the
  `ModelRouter` strategy slot.

**`KeyPool`** (`core/llm/key_pool.py`)
- *Operations:* `acquire`, `mark_ok`, `mark_rate_limited`, `mark_auth_error`, `mark_error`, `usage`.
- *Invariant:* keys are never logged or returned; only `fingerprint(provider, key)` is exposed.

**`BriefKeeper`** (`manager/brief.py`), which pins the current `ProjectBrief` version to every task assignment so
every agent sees the full requirements and submission guidelines.

### 3.2.3 Domain objects (contracts, `core/contracts/domain.py`)

```mermaid
classDiagram
  class RequirementSet {
    requirements: Requirement[]
    constraints: Constraint[]
    deliverables: Deliverable[]
    evaluation_criteria: EvaluationCriterion[]
  }
  class Requirement {
    id
    text
    priority
    source: SourceRef
  }
  class ProjectBrief {
    version
    requirements
    guidelines: Guideline[]
  }
  class TaskGraph {
    tasks: PlanTask[]
    roadmap: Roadmap
  }
  class PlanTask {
    id
    capability
    depends_on
    acceptance_criteria
    covers: requirement ids
  }
  class ResearchReport
  class VerificationReport
  class CodeChangeSet
  class TestReport
  class DocBundle
  class ReviewReport
  RequirementSet *-- Requirement
  ProjectBrief --> RequirementSet : built from
  TaskGraph *-- PlanTask
  PlanTask ..> Requirement : covers
  ResearchReport <.. VerificationReport : checks
  CodeChangeSet <.. TestReport : tests
  ReviewReport ..> RequirementSet : verdict per requirement
  ReviewReport ..> TestReport
  ReviewReport ..> VerificationReport
  ReviewReport ..> DocBundle
```

### 3.2.4 State model

Task states (`core/contracts/states.py`):

```mermaid
stateDiagram-v2
  [*] --> CREATED
  CREATED --> READY : dependencies done
  READY --> ASSIGNED : agent chosen
  ASSIGNED --> ACCEPTED
  ACCEPTED --> RUNNING
  RUNNING --> RESULT_SUBMITTED
  RESULT_SUBMITTED --> COMPLETED
  RESULT_SUBMITTED --> REVIEWING
  REVIEWING --> COMPLETED
  REVIEWING --> NEEDS_REVISION
  NEEDS_REVISION --> READY
  RUNNING --> RETRY_SCHEDULED : transient failure
  RETRY_SCHEDULED --> READY
  RETRY_SCHEDULED --> DEAD_LETTERED : retries exhausted
  DEAD_LETTERED --> READY : replayed
  RUNNING --> FAILED
  CREATED --> BLOCKED : dependency failed
  RUNNING --> CANCELLED : user stop
  COMPLETED --> [*]
```

Project states: `CREATED → INGESTING → PLANNING → AWAITING_APPROVAL → EXECUTING → REVIEWING → COMPLETED`, with
`FAILED` and `CANCELLED` as end states.

### 3.2.5 Design patterns used

| Pattern | Where |
|---|---|
| State machine | `Manager` (project and task states), `AgentLifecycle` |
| Template method / plug-in | `BaseAgent.handle`; plug-in discovery in `core/runtime/discovery.py` |
| Strategy | LLM providers, stop policies, search providers, sandbox backends, model router (`llm_provider` slot) |
| Repository | task store, registry, account store, model store |
| Adapter | `RabbitBus` / `InMemoryBus`, model backends |
| Transactional outbox / inbox | `core/bus/outbox.py`, `core/bus/inbox.py`, `core/bus/pg_stores.py` |
| Observer / publish–subscribe | domain events on the bus → dashboard WebSocket feed |
| Chain of responsibility | cloud route chain → next key → next provider → local model |
| Composite | `CompositeCritic` combining programmatic and LLM critics |
