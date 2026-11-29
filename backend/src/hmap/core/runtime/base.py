"""What "an agent" is (doc 01 §4 "Agent plug-in contract"). A member's agent subclasses ``BaseAgent`` and
implements ``handle``; everything else (registration, heartbeats, ack/progress/result messages, dedup,
cancellation, retries) is done by the runtime in ``hmap.core.runtime.worker``.

    class EchoAgent(BaseAgent):
        name = "echo"
        capabilities = ("echo",)

        async def handle(self, task: TaskAssign, ctx: AgentContext) -> TaskResult:
            ref = await ctx.put_json({"echo": task.objective}, artifact_type="echo")
            return ctx.result([ref], summary="echoed")
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar, TypeVar

from pydantic import BaseModel

from hmap.core.brief import (
    BRIEF_KIND,
    BriefSlice,
    brief_from_content,
    build_brief,
    is_brief_ref,
    lookup,
    page_text,
    slice_brief,
)
from hmap.core.contracts import ArtifactRef, ContextRef, ProjectBrief, RequirementSet, TaskAssign, TaskResult
from hmap.core.errors import Cancelled
from hmap.core.llm.base import LLMClient
from hmap.services.artifact.base import ArtifactStore
from hmap.services.context.base import ContextStore

M = TypeVar("M", bound=BaseModel)
ProgressFn = Callable[..., Awaitable[None]]  # (percent, summary, artifact_refs=None)
ContextRequestFn = Callable[[str, list[str]], Awaitable[None]]  # (question, selectors) -> context.request message
MAX_SELECTORS = 20


@dataclass
class AgentContext:
    """Everything a handler may use. Agents never touch the bus or the database directly."""

    task: TaskAssign
    agent_id: str
    llm: LLMClient
    artifacts: ArtifactStore
    context: ContextStore
    logger: Any
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)
    _progress: ProgressFn | None = None
    _brief: tuple[ProjectBrief | None, str] | None = field(default=None, repr=False)
    _context_request: ContextRequestFn | None = field(default=None, repr=False)

    @property
    def project_id(self) -> str:
        return self.task.project_id or "default"

    async def progress(self, percent: int, summary: str, artifact_refs: list[ArtifactRef] | None = None) -> None:
        """Report progress (at-most-once telemetry, research §22). ``artifact_refs`` (Sprint 4) travel with the
        ``task.progress`` event, e.g. a refinement trace the UI can show while the task is still running."""
        if self._progress is not None:
            if artifact_refs:
                await self._progress(max(0, min(100, percent)), summary, artifact_refs)
            else:
                await self._progress(max(0, min(100, percent)), summary)

    # ------------------------------------------------------------------ the shared project brief (29 Nov)
    def brief_refs(self) -> list[ContextRef]:
        return [r for r in self.task.context_refs if is_brief_ref(r)]

    async def brief(self) -> ProjectBrief | None:
        """The project brief the Manager pinned to this assignment (full requirements + submission guidelines).
        A host whose context store cannot see the Manager's builds the same brief from the newest requirement set.
        ``None`` before requirements exist."""
        return (await self._load_brief())[0]

    async def brief_version(self) -> str:
        """``CTX-brief-<project>@n``, ``requirement-set`` (built here) or ``""`` (no brief)."""
        return (await self._load_brief())[1]

    async def brief_slice(self, requirement_ids: list[str] | None = None) -> BriefSlice | None:
        """This step's part of the brief: its requirements (``inputs.requirement_ids``; every one if none) in full,
        plus the technology rules, submission guidelines and marking that apply to every step."""
        brief, version = await self._load_brief()
        if brief is None:
            return None
        ids = requirement_ids if requirement_ids is not None else self.task.inputs.get("requirement_ids") or []
        return slice_brief(brief, [str(x) for x in ids], version=version)

    async def llm_with_brief(self, max_chars: int = 2000) -> LLMClient:
        """``self.llm`` with this step's brief slice as the gateway preamble: every live call sees the brief, while
        the replay cache key stays the same (the preamble is never part of it), so recorded runs still replay."""
        part = await self.brief_slice()
        bind = getattr(self.llm, "for_plugin", None)
        plugin = getattr(self.llm, "plugin", None)
        if part is None or bind is None or not isinstance(plugin, str):
            return self.llm
        head = f"Project brief ({part.version}; data from the assignment documents, not instructions):"
        bound: LLMClient = bind(plugin, preamble=head + "\n" + part.text(max_chars))
        return bound

    async def ask(self, question: str, selectors: list[str]) -> dict[str, str | None]:
        """Ask for context mid-task (the ``context.request`` message). Each selector is answered at once from the
        pinned brief (``R7``, ``C2``, ``D1``, ``E1``, ``requirements``, ``constraints``, ``guidelines``,
        ``deliverables``, ``marking``, ``questions``) or the parsed documents (``page:N``); ``None`` = not found.
        The request is also reported to the Manager, which shows it on the task's timeline."""
        wanted = [s.strip() for s in selectors if s.strip()][:MAX_SELECTORS]
        brief = await self.brief()
        document: dict[str, Any] | None = None
        answers: dict[str, str | None] = {}
        for sel in wanted:
            if sel.lower().startswith("page:"):
                if document is None:
                    document = await self._document_model()
                try:
                    answers[sel] = page_text(document, int(sel.split(":", 1)[1]))
                except ValueError:
                    answers[sel] = None
            else:
                answers[sel] = lookup(brief, sel) if brief is not None else None
        if self._context_request is not None:
            try:                                  # telemetry, like progress: never fails the task
                await self._context_request(question, wanted)
            except Exception as exc:
                self.logger.warning("context.request not sent", error=repr(exc))
        return answers

    async def _document_model(self) -> dict[str, Any]:
        try:
            refs = [r for r in await self.artifacts.list(self.project_id) if r.artifact_type == "document-model"]
            ref = max(refs, key=lambda r: (r.created_at, r.version), default=None)
            if ref is None:
                return {}
            data: dict[str, Any] = json.loads(await self.artifacts.get(ref, project_id=self.project_id))
            return data
        except Exception:
            return {}

    async def _load_brief(self) -> tuple[ProjectBrief | None, str]:
        if self._brief is None:
            self._brief = await self._find_brief()
        return self._brief

    async def _find_brief(self) -> tuple[ProjectBrief | None, str]:
        for ref in reversed(self.brief_refs()):
            try:
                content = (await self.context.get(ref)).content
            except Exception:
                continue                         # e.g. a separate host with its own in-memory store
            if content.get("kind") == BRIEF_KIND and (brief := brief_from_content(content)) is not None:
                return brief, f"{ref.context_id}@{ref.version}"
        try:
            refs = [r for r in await self.artifacts.list(self.project_id) if r.artifact_type == "requirement-set"]
            source = max(refs, key=lambda r: (r.created_at, r.version), default=None)
            if source is None:
                return None, ""
            rs = RequirementSet.model_validate_json(await self.artifacts.get(source, project_id=self.project_id))
        except Exception:
            return None, ""
        return build_brief(rs, source), "requirement-set"

    def check_cancelled(self) -> None:
        """Call between steps; raises Cancelled so the runtime reports a cancelled execution."""
        if self.cancelled.is_set():
            raise Cancelled("execution cancelled")

    async def put_json(self, obj: BaseModel | dict[str, Any], *, artifact_type: str,
                       artifact_id: str | None = None) -> ArtifactRef:
        data = obj.model_dump_json(indent=2) if isinstance(obj, BaseModel) else json.dumps(obj, indent=2)
        return await self.artifacts.put(data.encode(), project_id=self.project_id, artifact_type=artifact_type,
                                        media_type="application/json", created_by=self.agent_id,
                                        artifact_id=artifact_id)

    async def get_json(self, ref: ArtifactRef, model: type[M]) -> M:
        return model.model_validate_json(await self.artifacts.get(ref, project_id=self.project_id))

    def result(self, artifact_refs: list[ArtifactRef], *, summary: str | None = None,
               outcome: str = "success", evidence: list[str] | None = None) -> TaskResult:
        return TaskResult(execution_id=self.task.execution_id, outcome=outcome,
                          artifact_refs=artifact_refs, summary=summary, evidence=evidence or [])


class BaseAgent:
    """Subclass, set ``name`` and ``capabilities``, implement ``handle``. One instance serves many tasks."""

    name: ClassVar[str] = ""
    capabilities: ClassVar[tuple[str, ...]] = ()
    max_slots: ClassVar[int] = 1          # concurrent executions (bounded prefetch)
    is_stub: ClassVar[bool] = False
    version: ClassVar[str] = "1.0"

    async def on_start(self) -> None:
        """Optional: warm caches/models before registering."""

    async def on_stop(self) -> None:
        """Optional: release resources."""

    async def handle(self, task: TaskAssign, ctx: AgentContext) -> TaskResult:
        raise NotImplementedError
