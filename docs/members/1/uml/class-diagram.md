# hmap — UML class diagram (final state, 30 Nov)

Names are from `backend/src/hmap`. `<<interface>>` = Python `Protocol`. All eleven members' agents are real; the shared project brief and the combined judge were added after the sprints (29 Nov, [design](../brief-and-judge-plan.md)). The other UML views (use cases, components, sequence, states, deployment) are in [hmap-uml.html](hmap-uml.html).

```mermaid
classDiagram
  direction TB

  %% ---------- Plug-in framework (M1) ----------
  class Plugin {
    +name: str
    +agents: list~BaseAgent~
    +router: APIRouter
    +manager_hooks: list~Hook~
    +provides: dict
    +refiners: dict
    +priority: int
  }
  class Hook {
    +event_type: str
    +capability: str
    +fn: HookFn
  }

  %% ---------- Agent runtime (M1) ----------
  class BaseAgent {
    <<abstract>>
    +capabilities: list~str~
    +on_start() None
    +on_stop() None
    +handle(task: TaskAssign, ctx: AgentContext) TaskResult
  }
  class AgentContext {
    +llm: LLMClient
    +artifacts: ArtifactStore
    +context: ContextStore
    +progress(percent: int, summary: str) None
    +check_cancelled() None
    +put_json(obj, artifact_type: str) ArtifactRef
    +get_json(ref: ArtifactRef, model) Contract
    +result(artifact_refs: list) TaskResult
    +brief() ProjectBrief
    +brief_slice(requirement_ids) BriefSlice
    +llm_with_brief() LLMClient
    +ask(question, selectors) dict
  }
  class AgentWorker {
    -state: Lifecycle
    -inbox: InboxStore
    +start() None
    +register() None
    +heartbeat() None
    +on_delivery(d: Delivery) None
    -stale_brief(task) tuple
  }
  class AgentHost {
    +build_workers() list~AgentWorker~
    +start() None
    +stop(reason: str) None
  }

  %% ---------- Member agents ----------
  class StubAgent {
    priority = 0
  }
  class DocIntelAgent {
    M2 · document.extract
  }
  class PlanningAgent {
    M3 · plan.generate / plan.replan
  }
  class RefineAgent {
    M4 · refine.run
  }
  class ResearchAgent {
    M5 · research.run
  }
  class VerifyAgent {
    M6 · verify.claims
  }
  class CodingAgent {
    M7 · code.implement / code.revise
  }
  class TestingAgent {
    M8 · test.run
  }
  class DocAgent {
    M9 · docs.generate / docs.update
  }
  class ReviewAgent {
    M10 · review.final
  }

  %% ---------- Messaging (M1) ----------
  class Bus {
    <<interface>>
    +send_command(capability: str, env: Envelope) None
    +publish_event(e: DomainEvent) None
    +send_reply(env: Envelope) None
    +consume_commands(capability: str, handler) Subscription
    +consume_replies(handler) Subscription
    +subscribe_events(pattern: str, handler) Subscription
    +dead_letters() list~DeadLetter~
  }
  class InMemoryBus
  class RabbitBus
  class OutboxPublisher {
    +flush(limit: int) int
  }
  class Envelope {
    +message_id: str
    +message_type: str
    +schema_version: str
    +sender: AgentRef
    +correlation_id: str
    +traceparent: str
    +task_id: str
    +execution_id: str
    +payload: dict
  }
  class DomainEvent {
    +event_type: str
    +aggregate_id: str
    +project_id: str
    +data: dict
  }

  %% ---------- Manager (M1) ----------
  class ManagerHandle {
    <<interface>>
    +create_task(project_id, capability, objective) str
    +submit_graph(project_id, graph: TaskGraph) None
    +replace_graph(project_id, graph: TaskGraph) dict
    +emit(e: DomainEvent) None
    +get_task(task_id: str) dict
  }
  class Manager {
    +briefs: BriefKeeper
    +create_project(name: str) str
    +start_run(project_id: str) int
    +approve(project_id: str, approved: bool) None
    +cancel_task(task_id: str) bool
    +stop_project(project_id: str) int
    +replay_dead_letter(task_id: str) dict
    +handle_message(env: Envelope) None
    +tick() None
  }
  class TaskStore {
    <<interface>>
  }
  class InMemoryTaskStore
  class PostgresTaskStore
  class GraphExecutor {
    <<interface>>
  }
  class NaiveTopologicalExecutor
  class LayerParallelExecutor {
    M3 strategy slot
  }
  class RecoveryStrategy {
    <<interface>>
  }
  class ReviewRecovery {
    M10 strategy slot
  }
  class BriefKeeper {
    +pin(project_id: str) PinnedBrief
  }

  %% ---------- LLM gateway (M1) ----------
  class LLMClient {
    <<interface>>
    +generate(role: Role, messages, schema) LLMResponse
    +classify(state: str, questions) list~ClassifyAnswer~
    +embed(texts: list) list
  }
  class Gateway {
    -mode: live | record | replay | fake
    -preamble: str
    +decide(state: dict, questions) list~ClassifyAnswer~
    +for_plugin(name: str, preamble: str) Gateway
  }
  class DeciderClient {
    +model: str
    +decide(state: dict, questions) list~ClassifyAnswer~
  }
  class RouteStrategy {
    <<interface>>
  }
  class ModelRouter {
    M11 strategy slot
  }
  class ReplayCache
  class CloudRouter
  class KeyPool {
    +acquire(exclude) KeyLease
    +mark_ok(fp: str) None
    +mark_rate_limited(fp: str, retry_after: float) float
    +mark_auth_error(fp: str) bool
    +usage() dict
  }
  class FakeLLM

  %% ---------- Services (M1) ----------
  class ArtifactStore {
    <<interface>>
    +put(data: bytes, project_id, artifact_type) ArtifactRef
    +get(ref: ArtifactRef, project_id) bytes
    +delete_project(project_id) int
  }
  class LocalFSArtifactStore
  class Registry {
    <<interface>>
    +register(msg) AgentRecord
    +heartbeat(msg) AgentRecord
    +find_candidates(capability: str) list~AgentRecord~
    +expire_leases() list~AgentRecord~
  }
  class ContextStore {
    <<interface>>
    +create(project_id, content: dict) ContextRef
    +get(ref: ContextRef) ContextSnapshot
    +latest(context_id: str) ContextRef
    +is_stale(ref: ContextRef) bool
  }
  class AccountService {
    +register(name, email, password) SessionInfo
    +login(email, password) SessionInfo
    +resolve(token: str) SessionInfo
    +request_reset(email: str) None
    +reset_password(token, new: str) None
    +issue_ticket(info: SessionInfo) str
  }

  %% ---------- Data contracts ----------
  class ArtifactRef {
    +artifact_id: str
    +version: int
    +sha256: str
    +media_type: str
    +artifact_type: str
  }
  class RequirementSet {
    +project_id: str
    +requirements: list~Requirement~
    +constraints: list
    +deliverables: list
    +evaluation_criteria: list
  }
  class Requirement {
    +id: str
    +text: str
    +type: functional | non_functional
    +priority: must | should | could
    +confidence: float
  }
  class TaskGraph {
    +project_id: str
    +version: int
    +tasks: list~PlanTask~
    +roadmap: Roadmap
    +coverage_matrix: dict
  }
  class PlanTask {
    +id: str
    +title: str
    +agent_capability: str
    +requirement_ids: list
    +depends_on: list
    +phase: str
  }
  class ResearchReport {
    +task_id: str
    +claims: list~Claim~
    +evidence: list~Evidence~
    +coverage: dict
    +stop_reason: str
  }
  class Claim {
    +id: str
    +text: str
    +evidence_ids: list
  }
  class Evidence {
    +id: str
    +url: str
    +quote: str
    +retrieved_at: datetime
  }

  class ProjectBrief {
    +project_id: str
    +requirements: list~Requirement~
    +constraints: list
    +deliverables: list
    +guidelines: list~Guideline~
  }
  class Guideline {
    +id: str
    +kind: format | process | resource | other | deliverable
    +text: str
  }
  class VerificationReport {
    +claim_verdicts: list
    +follow_up_questions: list
  }
  class CodeChangeSet {
    +workspace_ref: ArtifactRef
    +patch_ref: ArtifactRef
    +files_changed: list
  }
  class TestReport {
    +stages: list
    +failures: list
    +coverage: float
  }
  class DocBundle {
    +readme_ref: ArtifactRef
    +accuracy_report: dict
  }
  class ReviewReport {
    +requirement_results: list
    +rubric_scores: list
    +revision_requests: list
    +recommendation: str
  }

  %% ---------- Combined judge (M10 + core, 29 Nov) ----------
  class Judge {
    +mode: single | combined
    +style: binary | three_way | score
    +final: judge | decider
    +verdict(item: Item) Verdict
  }
  class Screen {
    +verdict: clear | issue | unsure
    +p_issue: float
    +parts: list~int~
    +severity: PARTIAL | FAIL
  }
  class JudgeVote {
    +verdict: Verdict
    +rationale: str
    +cited: list
    +by: judge | decider
  }

  %% ---------- Relationships ----------
  Plugin "1" o-- "*" BaseAgent : declares
  Plugin "1" o-- "*" Hook : declares
  Hook ..> ManagerHandle : called with

  BaseAgent <|-- StubAgent
  BaseAgent <|-- DocIntelAgent
  BaseAgent <|-- PlanningAgent
  BaseAgent <|-- RefineAgent
  BaseAgent <|-- ResearchAgent
  BaseAgent <|-- VerifyAgent
  BaseAgent <|-- CodingAgent
  BaseAgent <|-- TestingAgent
  BaseAgent <|-- DocAgent
  BaseAgent <|-- ReviewAgent
  BaseAgent ..> AgentContext : uses

  AgentHost "1" *-- "*" AgentWorker : runs
  AgentWorker "1" --> "1" BaseAgent : wraps
  AgentWorker ..> AgentContext : creates per task
  AgentWorker --> Bus
  AgentContext --> LLMClient
  AgentContext --> ArtifactStore
  AgentContext --> ContextStore

  Bus <|.. InMemoryBus
  Bus <|.. RabbitBus
  Bus ..> Envelope : carries
  Bus ..> DomainEvent : carries
  OutboxPublisher --> Bus

  ManagerHandle <|.. Manager
  Manager "1" --> "1" TaskStore
  Manager "1" --> "1" GraphExecutor
  Manager --> OutboxPublisher
  Manager --> Registry
  Manager --> ArtifactStore
  TaskStore <|.. InMemoryTaskStore
  TaskStore <|.. PostgresTaskStore
  GraphExecutor <|.. NaiveTopologicalExecutor
  NaiveTopologicalExecutor <|-- LayerParallelExecutor
  Manager --> RecoveryStrategy
  RecoveryStrategy <|.. ReviewRecovery
  Manager *-- BriefKeeper
  BriefKeeper --> ContextStore
  BriefKeeper ..> ProjectBrief : pins as CTX-brief@n
  AgentContext ..> ProjectBrief : reads

  LLMClient <|.. Gateway
  LLMClient <|.. FakeLLM
  Gateway *-- ReplayCache
  Gateway *-- CloudRouter
  CloudRouter --> KeyPool
  Gateway *-- DeciderClient
  DeciderClient --> KeyPool
  Gateway --> RouteStrategy
  RouteStrategy <|.. ModelRouter

  ArtifactStore <|.. LocalFSArtifactStore
  ArtifactStore ..> ArtifactRef : returns

  RequirementSet "1" *-- "1..*" Requirement
  TaskGraph "1" *-- "1..*" PlanTask
  PlanTask ..> Requirement : traces to
  ResearchReport "1" *-- "*" Claim
  ResearchReport "1" *-- "*" Evidence
  Claim ..> Evidence : cites

  DocIntelAgent ..> RequirementSet : produces
  PlanningAgent ..> TaskGraph : produces
  ResearchAgent ..> ResearchReport : produces
  VerifyAgent ..> VerificationReport : produces
  CodingAgent ..> CodeChangeSet : produces
  TestingAgent ..> TestReport : produces
  DocAgent ..> DocBundle : produces
  ReviewAgent ..> ReviewReport : produces
  Manager ..> TaskGraph : executes
  RequirementSet ..> ProjectBrief : built into
  ProjectBrief "1" *-- "*" Guideline
  ReviewAgent --> Judge
  Judge ..> Screen : Decider step 1
  Judge "1" *-- "*" JudgeVote
  Judge --> LLMClient : Qwen explains, Decider rules
```

## Legend

| Notation | Meaning |
|---|---|
| `<|--` | inheritance (subclass) |
| `<|..` | realization (class implements an interface / Protocol) |
| `*--` | composition (part cannot exist without the whole) |
| `o--` | aggregation (whole refers to parts that exist on their own) |
| `-->` | association (holds a reference) |
| `..>` | dependency (uses / produces / is called with) |
