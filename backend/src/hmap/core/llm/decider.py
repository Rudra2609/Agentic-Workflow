"""Perplexity Decider over OpenRouter's Decisions API (29 Nov, combined judge; doc members/1/brief-and-judge-plan.md).

A Decisions model writes no text: it reads ``state`` and returns, per named question, typed answers with
probabilities in about a second. ``ClassifyQuestion`` maps onto it directly:

- ``bool``   -> ``noul``   (answer ``{"noul": p}``: probability of "true"); returned as ``yes``/``no`` probabilities
- ``choice`` -> ``choice`` (answer ``{"choice": label, "probabilities": {...}}``)
- ``score``  -> ``score``  (ordered levels, lowest first; answer ``{"score": expected, "probabilities":
  {"0": p, ...}}``); returned with the probabilities keyed by the question's own level labels

Keys come from ``HMAP_OPENROUTER_API_KEYS`` through the platform :class:`KeyPool` (shared with OpenRouter chat
routes): 429 cools that key and the next is tried at once; 401/403 disables it. :meth:`DeciderClient.decide` returns
``None`` when nothing could answer (no usable key, every key refused, a refusal, an unexpected reply) so the caller
always falls back to its normal judge. Logs carry the key fingerprint only, never the key or the content.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx

from hmap.core.config import Settings
from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion
from hmap.core.llm.key_pool import KeyPool
from hmap.core.tracing import get_logger

log = get_logger("hmap.llm.decider")

DEFAULT_TIMEOUT = 60.0
MAX_ATTEMPTS = 6
PROVIDER = "openrouter"


def to_api_question(q: ClassifyQuestion) -> dict[str, Any]:
    if q.kind == "bool":
        criteria = {"true": q.criteria.get("yes", "yes"), "false": q.criteria.get("no", "no")}
        return {"type": "noul", "instructions": q.instructions or q.name, "criteria": criteria}
    options = list(q.options) or (["1", "2", "3", "4", "5"] if q.kind == "score" else [])
    if not options:
        raise ValueError(f"decider question {q.name!r} ({q.kind}) has no options")
    if q.kind == "score":                  # native ordered rubric: level descriptions, lowest first
        return {"type": "score", "instructions": q.instructions or q.name,
                "criteria": [q.criteria.get(o, o) for o in options]}
    return {"type": "choice", "instructions": q.instructions or q.name,
            "criteria": {o: q.criteria.get(o, o) for o in options}}


def from_api_answer(q: ClassifyQuestion, raw: Any) -> ClassifyAnswer | None:
    """``None`` for a refusal or a reply that does not fit the question."""
    if not isinstance(raw, dict) or raw.get("refusal"):
        return None
    if q.kind == "bool":
        p = raw.get("noul")
        if not isinstance(p, int | float) or isinstance(p, bool):
            return None
        p = min(1.0, max(0.0, float(p)))
        return ClassifyAnswer(name=q.name, answer="yes" if p >= 0.5 else "no",
                              probabilities={"yes": round(p, 4), "no": round(1.0 - p, 4)})
    if q.kind == "score":
        return _score_answer(q, raw)
    choice = raw.get("choice")
    given = raw.get("probabilities")
    probs: dict[str, Any] = given if isinstance(given, dict) else {}
    options = list(q.options) or ["1", "2", "3", "4", "5"]
    if choice not in options:
        return None
    clean = {str(k): round(float(v), 4) for k, v in probs.items()
             if k in options and isinstance(v, int | float) and not isinstance(v, bool)}
    return ClassifyAnswer(name=q.name, answer=str(choice), probabilities=clean or {str(choice): 1.0})


def _score_answer(q: ClassifyQuestion, raw: dict[str, Any]) -> ClassifyAnswer | None:
    """Level indexes (``"0"``, ``"1"``...) -> the question's level labels; the answer is the most likely level."""
    options = list(q.options) or ["1", "2", "3", "4", "5"]
    given = raw.get("probabilities")
    if not isinstance(given, dict):
        return None
    probs: dict[str, float] = {}
    for k, v in given.items():
        try:
            idx = int(k)
        except (TypeError, ValueError):
            continue
        if 0 <= idx < len(options) and isinstance(v, int | float) and not isinstance(v, bool):
            probs[options[idx]] = round(float(v), 4)
    if not probs:
        return None
    return ClassifyAnswer(name=q.name, answer=max(probs, key=lambda o: probs[o]), probabilities=probs)


class DeciderClient:
    def __init__(self, url: str, model: str, pool: KeyPool, client: httpx.AsyncClient, *,
                 owns_client: bool = False) -> None:
        self.url = url
        self.model = model
        self.pool = pool
        self._client = client
        self._owns_client = owns_client
        self.calls = 0
        self.refused = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.last_usage: tuple[int, int] = (0, 0)

    def __repr__(self) -> str:
        return f"DeciderClient({self.model}, {len(self.pool)} key(s))"

    @classmethod
    def from_settings(cls, settings: Settings, *, pool: KeyPool | None = None, client: httpx.AsyncClient | None = None,
                      clock: Callable[[], float] = time.monotonic) -> "DeciderClient | None":
        """``None`` without OpenRouter keys. ``pool``: the cloud router's OpenRouter pool, so cool-downs are shared."""
        if pool is None:
            keys = settings.cloud_keys(PROVIDER)
            if not keys:
                return None
            pool = KeyPool(PROVIDER, keys, clock=clock)
        owns = client is None
        return cls(settings.decider_url, settings.decider_model, pool,
                   client if client is not None else httpx.AsyncClient(timeout=DEFAULT_TIMEOUT), owns_client=owns)

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        if not questions:
            return []
        try:
            body = {"model": self.model, "state": state,
                    "questions": {q.name: to_api_question(q) for q in questions}}
        except ValueError:
            return None
        tried: set[str] = set()
        for _ in range(MAX_ATTEMPTS):
            lease = self.pool.acquire(exclude=tried)
            if lease is None:
                break
            tried.add(lease.fingerprint)
            started = time.perf_counter()
            outcome = "error"
            try:
                resp = await self._client.post(self.url, json=body, headers={
                    "Authorization": f"Bearer {lease.secret()}", "Content-Type": "application/json"})
            except httpx.HTTPError as exc:
                self.pool.mark_error(lease.fingerprint)
                self._log(lease.fingerprint, "error", started, error_kind=type(exc).__name__)
                continue
            if resp.status_code == 429:
                retry_after = _retry_after(resp)
                self.pool.mark_rate_limited(lease.fingerprint, retry_after)
                self.refused += 1
                self._log(lease.fingerprint, "rate_limited", started, retry_after=retry_after)
                continue
            if resp.status_code in (401, 403):
                self.pool.mark_auth_error(lease.fingerprint)
                self._log(lease.fingerprint, "auth_error", started, status=resp.status_code)
                continue
            if resp.status_code >= 500:
                self.pool.mark_error(lease.fingerprint)
                self._log(lease.fingerprint, "error", started, status=resp.status_code)
                continue
            if resp.status_code != 200:            # 400: request the model cannot serve; another key won't help
                self._log(lease.fingerprint, "rejected", started, status=resp.status_code)
                return None
            try:
                data = resp.json()
                raw = data.get("answers") or {}
                usage = data.get("usage") or {}
                if not isinstance(raw, dict) or not isinstance(usage, dict):
                    raise TypeError("answers/usage are not objects")
            except Exception:
                self._log(lease.fingerprint, "bad_reply", started)
                return None
            used_in, used_out = int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)
            self.pool.mark_ok(lease.fingerprint, input_tokens=used_in, output_tokens=used_out)
            self.calls += 1
            self.input_tokens += used_in
            self.output_tokens += used_out
            self.last_usage = (used_in, used_out)
            answers = [from_api_answer(q, raw.get(q.name)) for q in questions]
            outcome = "ok" if all(a is not None for a in answers) else "refusal"
            self._log(lease.fingerprint, outcome, started, input_tokens=usage.get("input_tokens"))
            if outcome != "ok":
                return None
            return [a for a in answers if a is not None]
        return None

    def _log(self, fp: str, outcome: str, started: float, **extra: Any) -> None:
        level = "info" if outcome == "ok" else "warning"
        getattr(log, level)("llm.decider.call", provider=PROVIDER, model=self.model, key=fp, outcome=outcome,
                            latency_s=round(time.perf_counter() - started, 4), **extra)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None
