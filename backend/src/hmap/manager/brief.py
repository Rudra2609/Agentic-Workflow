"""The Manager's side of the shared project brief (29 Nov): keep one versioned brief per project in the context store
and hand its ``ContextRef`` to every assignment (``TaskAssign.context_refs``).

The brief follows the project's newest ``requirement-set`` artifact. A new requirement set (a re-extraction, a user
edit) gives the next brief version (``CTX-brief-<project>@n+1``); assignments made after that pin the new version,
and a worker that still holds the old one rebases (``hmap.core.runtime.worker``). Before requirements exist (the
extract and plan steps) there is no brief and assignments are unchanged.
"""

import asyncio
from dataclasses import dataclass

from hmap.core.brief import REQUIREMENT_SET_TYPE, brief_content, brief_context_id, brief_from_content, build_brief
from hmap.core.contracts import ArtifactRef, ContextRef, RequirementSet
from hmap.core.tracing import get_logger
from hmap.services.artifact.base import ArtifactStore
from hmap.services.context.base import ContextStore

log = get_logger("hmap.manager.brief")


@dataclass(frozen=True)
class PinnedBrief:
    ref: ContextRef
    created: bool          # this call wrote a new version (the Manager announces it as ``context.updated``)
    source: ArtifactRef | None


def newest_requirement_set(refs: list[ArtifactRef]) -> ArtifactRef | None:
    sets = [r for r in refs if r.artifact_type == REQUIREMENT_SET_TYPE]
    return max(sets, key=lambda r: (r.created_at, r.version), default=None)


class BriefKeeper:
    def __init__(self, artifacts: ArtifactStore, contexts: ContextStore) -> None:
        self.artifacts = artifacts
        self.contexts = contexts
        self._pinned: dict[str, tuple[tuple[str, int], ContextRef]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def pin(self, project_id: str) -> PinnedBrief | None:
        """The brief for the project's newest requirement set, written first if needed. ``None`` without a
        requirement set, or when it cannot be read (the assignment then goes out without a brief, as before)."""
        lock = self._locks.setdefault(project_id, asyncio.Lock())
        async with lock:
            try:
                return await self._pin(project_id)
            except Exception as exc:   # never block an assignment on the brief
                log.warning("project brief unavailable", project_id=project_id, error=type(exc).__name__)
                cached = self._pinned.get(project_id)
                return None if cached is None else PinnedBrief(cached[1], False, None)

    async def _pin(self, project_id: str) -> PinnedBrief | None:
        source = newest_requirement_set(await self.artifacts.list(project_id))
        if source is None:
            return None
        key = (source.artifact_id, source.version)
        cached = self._pinned.get(project_id)
        if cached is not None and cached[0] == key:
            return PinnedBrief(cached[1], False, source)
        cid = brief_context_id(project_id)
        current = await self._current(cid)
        if current is not None and current[1] is not None and _same_source(current[1], source):
            self._pinned[project_id] = (key, current[0])        # e.g. after a restart: reuse, no new version
            return PinnedBrief(current[0], False, source)
        rs = RequirementSet.model_validate_json(await self.artifacts.get(source, project_id=project_id))
        brief = build_brief(rs.model_copy(update={"project_id": project_id}), source)
        ref = await self.contexts.create(project_id, brief_content(brief), author="manager", context_id=cid,
                                         change_summary=f"requirements {source.artifact_id}@{source.version}")
        self._pinned[project_id] = (key, ref)
        log.info("project brief written", project_id=project_id, context=f"{ref.context_id}@{ref.version}",
                 requirements=len(brief.requirements), guidelines=len(brief.guidelines))
        return PinnedBrief(ref, True, source)

    async def _current(self, cid: str) -> tuple[ContextRef, ArtifactRef | None] | None:
        try:
            ref = await self.contexts.latest(cid)
        except Exception:      # ContextNotFound (memory or Postgres store)
            return None
        brief = brief_from_content((await self.contexts.get(ref)).content)
        return ref, brief.source if brief is not None else None


def with_brief(refs: list[ContextRef], brief: ContextRef | None) -> list[ContextRef]:
    """The task's own context refs plus the pinned brief (an older brief ref is replaced, never duplicated)."""
    if brief is None:
        return list(refs)
    return [r for r in refs if r.context_id != brief.context_id] + [brief]


def _same_source(a: ArtifactRef, b: ArtifactRef) -> bool:
    return (a.artifact_id, a.version, a.sha256) == (b.artifact_id, b.version, b.sha256)

