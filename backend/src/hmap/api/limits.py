"""Load limits for a laptop that serves a team (deployment, 2026-12-01).

Every route that starts work asks :func:`admit` first. Limits come from settings and 0 means no limit, so a laptop
demo behaves as before. Projects waiting for a human (plan approval) do not count as working: they use nothing.
Refusals are 429 with a ``Retry-After`` and a message a user can act on.
"""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from hmap.core.config import Settings
from hmap.core.contracts import ProjectState
from hmap.manager.manager import Manager
from hmap.manager.records import ProjectRecord

WORKING = frozenset({ProjectState.INGESTING, ProjectState.PLANNING, ProjectState.EXECUTING, ProjectState.REVIEWING})


def _busy(message: str, retry_after: int = 60) -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=message, headers={"Retry-After": str(retry_after)})


def require_cloud_ok(settings: Settings, cloud_ok: bool | None) -> None:
    """A project kept on local models cannot run on a server whose local models are off (``HMAP_LOCAL_MODELS``)."""
    if cloud_ok is False and not settings.local_models:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail="This server has no local models, so every project uses the team's cloud models. "
                                   "Leave cloud models allowed.")


def _live(projects: list[ProjectRecord]) -> list[ProjectRecord]:
    return [p for p in projects if p.deleted_at is None]


async def admit(m: Manager, settings: Settings, user_id: str, *, project_id: str | None = None,
                new_project: bool = False, starts_work: bool = True, starts_run: bool = True) -> None:
    """Raise 429 when this request would start more work than the server allows. ``project_id`` is the project the
    work belongs to (it is not counted against itself); ``new_project`` checks the per-account project count;
    ``starts_work`` the projects working at once; ``starts_run`` (implies work) the daily run quota."""
    if not (settings.max_active_projects or settings.max_active_projects_per_user or settings.max_runs_per_day
            or settings.max_projects_per_user):
        return
    everyone = _live(await m.store.list_projects(owner_id=None))
    mine = [p for p in everyone if p.owner_id == user_id]
    if new_project and settings.max_projects_per_user and len(mine) >= settings.max_projects_per_user:
        raise _busy(f"You already have {len(mine)} projects, the most this server allows. Delete one you no longer "
                    "need, then try again.", retry_after=3600)
    if not (starts_work or starts_run):
        return
    working = [p for p in everyone if p.state in WORKING and p.project_id != project_id]
    my_working = [p for p in working if p.owner_id == user_id]
    if settings.max_active_projects_per_user and len(my_working) >= settings.max_active_projects_per_user:
        raise _busy(f"You already have {len(my_working)} project(s) working. Wait for one to finish (or stop it), "
                    "then try again.")
    if settings.max_active_projects and len(working) >= settings.max_active_projects:
        raise _busy("The server is busy with other people's projects right now. Try again in a few minutes.")
    if starts_run and settings.max_runs_per_day:
        since = datetime.now(UTC) - timedelta(days=1)
        runs = [r for p in mine for r in p.runs if r.started_at >= since]
        if len(runs) >= settings.max_runs_per_day:
            oldest = min(r.started_at for r in runs)
            wait = max(60, int((oldest + timedelta(days=1) - datetime.now(UTC)).total_seconds()))
            raise _busy(f"You have started {len(runs)} runs in the last 24 hours, the most this server allows. "
                        f"Try again in about {max(1, round(wait / 3600))} hour(s).", retry_after=wait)
