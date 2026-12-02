"""The LLM gateway (doc 01 §4, doc 02 §2): the only ``LLMClient`` implementation agents get.

Modes (``HMAP_LLM_MODE``):
- ``live``   — provider only.
- ``record`` — provider, and every raw request/response is written to the replay cache (overwriting).
- ``replay`` — cache only; no provider is constructed, zero network; a miss raises :class:`ReplayMissError`.
  Exception (Sprint 4): plug-ins listed in ``HMAP_LLM_RECORD_MISSING`` fetch a *missing* answer live and record it
  (existing recordings are never overwritten) — for filling in one plug-in's recordings while the rest replays.
- ``fake``   — every call is delegated to a :class:`FakeLLM`.

Role -> model comes from ``settings.role_map`` (all roles may alias one model). A missing role falls back to
``reasoner`` (``classify`` tries ``fast`` first), then errors. Heavy local chat calls run under
``asyncio.Semaphore(llm_max_concurrency)``.

Cloud (doc 02 §2.5, never required):
- **Team key pool** (:class:`~hmap.core.llm.cloud.CloudRouter`): roles listed in ``HMAP_CLOUD_ROLE_MAP`` try their
  ``provider:model`` routes in order, rotating each provider's keys; when every key is cooling/disabled/failing the
  call falls back to the local model. Built only in ``live``/``record`` mode and only when some mapped provider has
  keys. With no map configured, ``DEFAULT_CLOUD_ROLE_MAP`` sends every chat role cloud-first. Roles not in the map
  (and ``embed``) always stay local.
- **Legacy single provider** (deprecated ``HMAP_CLOUD_BASE_URL`` + ``HMAP_CLOUD_API_KEY``, or ``cloud=``): opt-in per
  call (``allow_cloud=True``) or per client (``cloud_ok=True``) for roles in ``cloud_roles``; any failure -> local.

Telemetry (Sprint 4): every ``generate`` / ``embed`` / ``read_images`` call is a ``chat <role>`` (etc.) client span
with the model, provider, token counts and whether the cache answered — never the prompt or the answer — and feeds
the ``hmap_llm_*`` metrics (latency, tokens, calls by outcome).

Routing (Sprint 11, the ``llm_provider`` plug-in slot): with a ``route`` strategy the gateway asks it before every
live chat call (never for replay hits, fake mode or embeddings) which cloud routes to try, in which order, and which
local model / provider to fall back to; ``None`` keeps the role maps. The replay key does not include the model, so
routing never changes what a replay answers.

Permission (both lanes): ``HMAP_CLOUD_OK=false`` or a client bound with ``cloud_ok=False`` (a local-only project) is a
hard "never call the cloud"; otherwise ``allow_cloud`` decides per call; when neither is given the key pool is used
for mapped roles, and the legacy provider is not.
"""

import asyncio
import base64
import copy
import hashlib
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from hmap.core.config import LLMMode, Settings
from hmap.core.errors import HmapError
from hmap.core.llm import classify as _classify
from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion, LLMResponse, LLMUsage, Message, Role
from hmap.core.llm.cache import (
    ReplayCache,
    cache_key,
    embed_key_ingredients,
    key_ingredients,
    validate_plugin_name,
)
from hmap.core.llm.cloud import CloudRouter
from hmap.core.llm.decider import DeciderClient
from hmap.core.llm.errors import LLMConfigError, LocalModelsDisabled, ReplayMissError, VisionUnavailable
from hmap.core.llm.fake import FakeLLM
from hmap.core.llm.providers.base import ChatProvider, ChatRequest, LocalProvider
from hmap.core.llm.providers.disabled import DisabledLocalProvider
from hmap.core.llm.providers.ollama import OllamaProvider
from hmap.core.llm.providers.openai_compat import OpenAICompatProvider
from hmap.core.llm.structured import MAX_REPAIRS, generate_structured, inline_refs
from hmap.core.plugins import RouteOutcome, RoutePlan, RouteQuery, RouteStrategy
from hmap.core.tracing import get_logger
from hmap.obs import metrics as obs_metrics
from hmap.obs import telemetry

log = get_logger("hmap.llm")

T = TypeVar("T", bound=BaseModel)

_FALLBACKS: dict[str, tuple[str, ...]] = {"classify": ("classify", "fast", "reasoner")}
CHAT_ROLES: frozenset[str] = frozenset({"fast", "reasoner", "coder", "judge", "classify"})


def resolve_model(role_map: dict[str, str], role: str) -> str:
    """``role`` -> model via ``HMAP_ROLE_MAP``; missing role -> ``reasoner`` (``classify`` -> ``fast`` first)."""
    chain = _FALLBACKS.get(role, (role, "reasoner"))
    for candidate in chain:
        if model := role_map.get(candidate):
            return model
    raise LLMConfigError(f"no model configured for role {role!r} (tried {', '.join(chain)}); set HMAP_ROLE_MAP, "
                         f"e.g. HMAP_ROLE_MAP=reasoner=qwen3:8b,embed=nomic-embed-text",
                         details={"role": role, "role_map": dict(role_map)})


def normalize_messages(messages: list[Message] | list[dict[str, str]]) -> list[Message]:
    return [m if isinstance(m, Message) else Message.model_validate(m) for m in messages]


class _Shared:
    """State shared by a gateway and every client bound with ``for_plugin``."""

    def __init__(self, settings: Settings, mode: LLMMode, local: LocalProvider | None, cloud: ChatProvider | None,
                 fake: FakeLLM | None, cache: ReplayCache, cloud_roles: frozenset[str],
                 router: CloudRouter | None, route: RouteStrategy | None = None) -> None:
        self.settings = settings
        self.route = route
        self.mode = mode
        self._local = local
        self.cloud = cloud
        self.router = router
        self.fake = fake if fake is not None else (FakeLLM() if mode == "fake" else None)
        self.cache = cache
        self.cloud_roles = cloud_roles
        self.semaphore = asyncio.Semaphore(max(1, settings.llm_max_concurrency))
        # the Perplexity Decider (combined judge, 29 Nov): only where the cloud router is built (live/record), sharing
        # its OpenRouter key pool when OpenRouter chat routes exist
        self.decider: DeciderClient | None = None
        self.decide_tokens = 0          # Decider input + output tokens through this gateway (live and replayed)
        if router is not None or (mode in ("live", "record") and settings.cloud_keys("openrouter")):
            shared_pool = router.backends["openrouter"].pool if router is not None and "openrouter" in \
                router.backends else None
            self.decider = DeciderClient.from_settings(settings, pool=shared_pool)
        listener = getattr(route, "observe_attempt", None)
        if router is not None and listener is not None:
            router.attempt_listener = listener

    @property
    def local(self) -> LocalProvider:
        if not self.settings.local_models:   # cloud keys only: never reach for Ollama
            return DisabledLocalProvider()
        if self._local is None:  # built lazily so replay/fake never touch the network stack
            self._local = OllamaProvider(self.settings.ollama_base_url, num_ctx=self.settings.ollama_num_ctx)
        return self._local


def encode_embeddings(vectors: list[list[float]]) -> dict[str, Any]:
    """Replay-cache form of embeddings: float16, little-endian, base64 per vector."""
    import base64
    import struct

    return {"encoding": "f16-b64", "dims": [len(v) for v in vectors],
            "embeddings_b64": [base64.b64encode(struct.pack(f"<{len(v)}e", *v)).decode("ascii") for v in vectors]}


def decode_embeddings(response: dict[str, Any]) -> list[list[float]] | None:
    """Both cache forms: ``embeddings`` (JSON numbers, older recordings) and ``embeddings_b64`` (float16)."""
    import base64
    import struct

    if isinstance(response.get("embeddings"), list):
        return [[float(x) for x in v] for v in response["embeddings"]]
    raw = response.get("embeddings_b64")
    if not isinstance(raw, list):
        return None
    out: list[list[float]] = []
    for item in raw:
        data = base64.b64decode(item)
        out.append(list(struct.unpack(f"<{len(data) // 2}e", data)))
    return out


class Gateway:
    def __init__(self, settings: Settings, *, local: LocalProvider | None = None, cloud: ChatProvider | None = None,
                 fake: FakeLLM | None = None, cache: ReplayCache | None = None, mode: LLMMode | None = None,
                 plugin: str = "default", preamble: str | None = None, prompt_version: str = "1",
                 cloud_ok: bool | None = None, cloud_roles: frozenset[str] | None = None,
                 cloud_router: CloudRouter | None = None, max_repairs: int = MAX_REPAIRS,
                 route: RouteStrategy | None = None) -> None:
        """``cloud`` (deprecated legacy lane) defaults to an :class:`OpenAICompatProvider` when ``cloud_base_url``
        and ``cloud_api_key`` are both set. ``cloud_router`` (the team key pool) defaults to
        :meth:`CloudRouter.from_settings` — ``None`` when no keys/role map are configured. Neither is built in
        ``replay``/``fake`` mode. ``cloud_ok``: ``None`` = not specified, ``False`` = this client never uses the
        cloud, ``True`` = also opt in to the legacy lane. ``preamble`` is gateway-injected system text: sent to the
        model and stored in the cache file, but never part of the cache key."""
        resolved_mode: LLMMode = mode or settings.llm_mode
        networked = resolved_mode in ("live", "record") or (resolved_mode == "replay"
                                                             and bool(settings.llm_record_missing))
        if cloud is None and settings.cloud_base_url and settings.cloud_api_key and networked:
            cloud = OpenAICompatProvider(settings.cloud_base_url, settings.cloud_api_key)
        if cloud_router is None and networked:
            cloud_router = CloudRouter.from_settings(settings)
        self._shared = _Shared(settings, resolved_mode, local, cloud, fake,
                               cache if cache is not None else ReplayCache(settings.llm_cache_dir),
                               cloud_roles if cloud_roles is not None else CHAT_ROLES,
                               cloud_router if networked else None, route)
        self.plugin = validate_plugin_name(plugin)
        self.preamble = preamble
        self.prompt_version = prompt_version
        self.cloud_ok = cloud_ok
        self.max_repairs = max_repairs

    # ------------------------------------------------------------------ binding / introspection
    def for_plugin(self, name: str, *, prompt_version: str | None = None, cloud_ok: bool | None = None,
                   preamble: str | None = None) -> "Gateway":
        """A client bound to plug-in ``name`` (its cache folder); providers, cache and semaphore are shared."""
        bound = copy.copy(self)
        bound.plugin = validate_plugin_name(name)
        if prompt_version is not None:
            bound.prompt_version = prompt_version
        if cloud_ok is not None:
            bound.cloud_ok = cloud_ok
        if preamble is not None:
            bound.preamble = preamble
        return bound

    def local_only(self) -> "Gateway":
        """The same client, but never the cloud (a local-only project); providers, cache and semaphore are shared."""
        bound = copy.copy(self)
        bound.cloud_ok = False
        return bound

    @property
    def mode(self) -> LLMMode:
        return self._shared.mode

    @property
    def cache(self) -> ReplayCache:
        return self._shared.cache

    @property
    def fake(self) -> FakeLLM | None:
        return self._shared.fake

    def model_for(self, role: str) -> str:
        return resolve_model(self._shared.settings.role_map, role)

    @property
    def cloud_router(self) -> CloudRouter | None:
        return self._shared.router

    @property
    def route(self) -> RouteStrategy | None:
        """The ``llm_provider`` strategy (Sprint 11), shared by every bound client; ``None``: the role maps decide."""
        return self._shared.route

    @property
    def decide_tokens(self) -> int:
        """Decider tokens used through this gateway and its bound copies (free model; reported, never billed)."""
        return self._shared.decide_tokens

    def cloud_usage(self) -> dict[str, dict[str, Any]]:
        """Per key fingerprint counters of the team key pool (for ``/api/llm/usage``); ``{}`` without a pool.
        Contains no secrets."""
        router = self._shared.router
        return router.usage() if router is not None else {}

    async def aclose(self) -> None:
        for provider in (self._shared._local, self._shared.cloud, self._shared.router, self._shared.decider):
            closer = getattr(provider, "aclose", None)
            if closer is not None:
                await closer()

    # ------------------------------------------------------------------ LLMClient
    async def generate(self, role: Role, messages: list[Message] | list[dict[str, str]], *,
                       schema: type[T] | None = None, max_tokens: int = 1024, temperature: float = 0.2,
                       think: bool = False, seed: int | None = None, allow_cloud: bool | None = None) -> LLMResponse:
        with telemetry.span(f"chat {role}", kind="client", attrs={
                "gen_ai.operation.name": "chat", "hmap.llm.role": role, "hmap.plugin": self.plugin,
                "hmap.llm.mode": self.mode, "hmap.llm.structured": schema is not None,
                "gen_ai.request.max_tokens": max_tokens, "gen_ai.request.temperature": temperature}) as span:
            try:
                resp = await self._generate(role, messages, schema=schema, max_tokens=max_tokens,
                                            temperature=temperature, think=think, seed=seed, allow_cloud=allow_cloud)
            except Exception as exc:
                obs_metrics.LLM_CALLS.labels(role, "none", "error").inc()
                span.error(exc, code=str(getattr(exc, "code", "")) or None)
                raise
            _span_usage(span, resp.usage)
            return resp

    async def _generate(self, role: Role, messages: list[Message] | list[dict[str, str]], *,
                        schema: type[T] | None, max_tokens: int, temperature: float, think: bool, seed: int | None,
                        allow_cloud: bool | None) -> LLMResponse:
        msgs = normalize_messages(messages)
        if self.mode == "fake":
            return await self._fake().generate(role, msgs, schema=schema, max_tokens=max_tokens,
                                               temperature=temperature, think=think, seed=seed)
        schema_json = schema.model_json_schema() if schema is not None else None
        send_format = inline_refs(schema_json) if schema_json is not None else None

        async def call(attempt_msgs: list[Message]) -> LLMResponse:
            return await self._complete(role, attempt_msgs, schema_json=schema_json, send_format=send_format,
                                        max_tokens=max_tokens, temperature=temperature, think=think, seed=seed,
                                        allow_cloud=allow_cloud)

        if schema is None:
            return await call(msgs)
        return await generate_structured(call, msgs, schema, max_repairs=self.max_repairs)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        with telemetry.span("embeddings", kind="client", attrs={
                "gen_ai.operation.name": "embeddings", "hmap.llm.role": "embed", "hmap.plugin": self.plugin,
                "hmap.llm.mode": self.mode, "hmap.llm.inputs": len(texts)}):
            return await self._embed(texts)

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        if self.mode == "fake":
            return await self._fake().embed(texts)
        ingredients = embed_key_ingredients(plugin=self.plugin, texts=texts)
        key = cache_key(ingredients)
        started = time.perf_counter()
        if self.mode == "replay":
            try:
                record = self._replay_record(key, ingredients)
            except ReplayMissError:
                if not self._records_missing:       # HMAP_LLM_RECORD_MISSING=<plugin>: embed live and record it
                    raise
            else:
                vectors = decode_embeddings(record.get("response", {}))
                if vectors is None:
                    raise ReplayMissError(f"LLM replay: cache entry for key {key} holds no embeddings")
                self._log("embed", str(record.get("model", "")), "cache", LLMUsage(cached=True), started, len(texts))
                return vectors
        model = self.model_for("embed")
        vectors = await self._shared.local.embed(model, texts)
        if self.mode == "record" or (self.mode == "replay" and self._records_missing):
            # half-precision, base64: far below what cosine ranking can notice; ~2 KB per 768-dim vector instead of
            # ~11 KB of indented JSON numbers (Sprint 5: the research corpus has thousands of chunks)
            self.cache.save(self.plugin, key, {
                "role": "embed", "prompt_version": self.prompt_version, "key_ingredients": ingredients,
                "model": model, "model_digest": None, "provider": self._shared.local.name,
                "request": {"model": model, "inputs": len(texts)}, "response": encode_embeddings(vectors)})
        self._log("embed", model, self._shared.local.name, LLMUsage(), started, len(texts))
        return vectors

    async def classify(self, state: str, questions: list[ClassifyQuestion]) -> list[ClassifyAnswer]:
        if self.mode == "fake":
            return await self._fake().classify(state, questions)
        schema = _classify.build_schema(questions)
        # cloud reasoning models (gpt-oss, Gemini) think before answering: with a small budget they return nothing
        # (Groq: 400 json_validate_failed) and every call fell back to the local model (found in Sprint 4)
        resp = await self.generate("classify", _classify.build_messages(state, questions), schema=schema,
                                   temperature=0.0, max_tokens=320 + 64 * len(questions))
        return _classify.to_answers(resp.parsed, questions)

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        """Typed answers with probabilities from the Perplexity Decider (combined judge, 29 Nov). ``None`` when it
        cannot answer: no OpenRouter keys, cloud not allowed (local-only project / ``HMAP_CLOUD_OK=false``), every key
        refused, or a replay miss. The caller then uses its normal judge, so ``None`` is never an error.
        Fake mode answers like ``classify``; record/replay store the answers under role ``decide``."""
        if self.mode == "fake":
            return await self._fake().classify(_decide_text(state), questions)
        if not self._cloud_permitted(None, legacy=False):
            return None
        ingredients = key_ingredients(
            plugin=self.plugin, role="decide", messages=[Message(role="user", content=_decide_text(state))],
            schema={"questions": [q.model_dump(mode="json") for q in questions]}, temperature=0.0, max_tokens=0,
            seed=None, think=False)
        key = cache_key(ingredients)
        started = time.perf_counter()
        if self.mode == "replay":
            try:
                record = self._replay_record(key, ingredients)
            except ReplayMissError:
                if not self._records_missing:
                    log.info("llm.decide.replay_miss", plugin=self.plugin)
                    return None
            else:
                response = record.get("response") or {}
                usage = response.get("usage") or {}
                self._shared.decide_tokens += int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
                self._log("decide", str(record.get("model", "")), "cache", LLMUsage(cached=True), started)
                return [ClassifyAnswer.model_validate(a) for a in response.get("answers") or []]
        decider = self._shared.decider
        if decider is None:
            return None
        answers = await decider.decide(state, questions)
        if answers is None:
            return None
        used_in, used_out = decider.last_usage
        self._shared.decide_tokens += used_in + used_out
        if self.mode == "record" or (self.mode == "replay" and self._records_missing):
            self.cache.save(self.plugin, key, {
                "role": "decide", "prompt_version": self.prompt_version, "key_ingredients": ingredients,
                "model": decider.model, "model_digest": None, "provider": "openrouter",
                "request": {"model": decider.model, "questions": [q.name for q in questions]},
                "response": {"answers": [a.model_dump(mode="json") for a in answers],
                             "usage": {"input_tokens": used_in, "output_tokens": used_out}}})
        self._log("decide", decider.model, "openrouter", LLMUsage(model=decider.model, provider="openrouter"),
                  started)
        return answers

    async def read_images(self, prompt: str, images: list[bytes], *, max_tokens: int = 4096) -> LLMResponse:
        with telemetry.span("chat vision", kind="client", attrs={
                "gen_ai.operation.name": "chat", "hmap.llm.role": "vision", "hmap.plugin": self.plugin,
                "hmap.llm.mode": self.mode, "hmap.llm.images": len(images)}) as span:
            resp = await self._read_images(prompt, images, max_tokens=max_tokens)
            _span_usage(span, resp.usage)
            return resp

    async def _read_images(self, prompt: str, images: list[bytes], *, max_tokens: int = 4096) -> LLMResponse:
        """Role ``vision`` (cloud only, doc 02 §2.5): ``prompt`` plus PNG/JPEG ``images`` to a vision model. The replay
        cache key holds the images' SHA-256, never the bytes. Raises :class:`VisionUnavailable` when no vision route
        can answer (none configured, cloud not allowed for this client, every key failed)."""
        if self.mode == "fake":
            return await self._fake().read_images(prompt, images, max_tokens=max_tokens)
        msgs = [Message(role="user", content=prompt)]
        ingredients = key_ingredients(plugin=self.plugin, role="vision", messages=msgs, schema=None, temperature=0.0,
                                      max_tokens=max_tokens, seed=None, think=False)
        ingredients["images"] = [hashlib.sha256(img).hexdigest() for img in images]
        key = cache_key(ingredients)
        started = time.perf_counter()
        if self.mode == "replay":
            record = self._replay_record(key, ingredients)
            response = record.get("response") or {}
            usage = LLMUsage.model_validate(response.get("usage") or {}).model_copy(
                update={"cached": True, "provider": "cache", "latency_s": 0.0})
            self._log("vision", usage.model, "cache", usage, started)
            return LLMResponse(text=str(response.get("text", "")), usage=usage)
        router = self._shared.router
        if router is None or not router.handles("vision") or not self._cloud_permitted(None, legacy=False):
            raise VisionUnavailable("no vision model available (needs a vision route in the team key pool and a "
                                    "project that allows cloud models)")
        request = ChatRequest(model="-", messages=self._with_preamble(msgs), role="vision", max_tokens=max_tokens,
                              temperature=0.0, images=[base64.b64encode(img).decode() for img in images])
        resp = await router.chat(request, plugin=self.plugin)
        if resp is None:
            raise VisionUnavailable("every vision route failed or is rate limited")
        if self.mode == "record":
            self.cache.save(self.plugin, key, {
                "role": "vision", "prompt_version": self.prompt_version, "key_ingredients": ingredients,
                "model": resp.usage.model, "model_digest": None, "provider": resp.usage.provider,
                "request": {"messages": request.messages, "images": ingredients["images"],
                            "options": {"temperature": 0.0, "num_predict": max_tokens}},
                "response": {"text": resp.text, "usage": resp.usage.model_dump(mode="json")}})
        self._log("vision", resp.usage.model, resp.usage.provider, resp.usage, started)
        return resp

    # ------------------------------------------------------------------ internals
    def _fake(self) -> FakeLLM:
        fake = self._shared.fake
        if fake is None:  # pragma: no cover - _Shared always creates one in fake mode
            raise LLMConfigError("fake mode without a FakeLLM")
        return fake

    def _replay_record(self, key: str, ingredients: dict[str, Any]) -> dict[str, Any]:
        record = self.cache.load(self.plugin, key)
        recorded_version = None
        if record is not None:
            recorded_version = str(record.get("prompt_version", "1"))
            if recorded_version == self.prompt_version:
                return record
        raise ReplayMissError(self.cache.describe_miss(self.plugin, key, ingredients,
                                                       prompt_version=self.prompt_version,
                                                       recorded_version=recorded_version),
                              details={"key": key, "plugin": self.plugin, "role": ingredients.get("role")})

    def _with_preamble(self, msgs: list[Message]) -> list[dict[str, str]]:
        out = [{"role": m.role, "content": m.content} for m in msgs]
        if self.preamble:
            out.insert(0, {"role": "system", "content": self.preamble})
        return out

    async def _complete(self, role: str, msgs: list[Message], *, schema_json: dict[str, Any] | None,
                        send_format: dict[str, Any] | None, max_tokens: int, temperature: float, think: bool,
                        seed: int | None, allow_cloud: bool | None) -> LLMResponse:
        ingredients = key_ingredients(plugin=self.plugin, role=role, messages=msgs, schema=schema_json,
                                      temperature=temperature, max_tokens=max_tokens, seed=seed, think=think)
        key = cache_key(ingredients)
        started = time.perf_counter()
        if self.mode == "replay":
            try:
                record = self._replay_record(key, ingredients)
            except ReplayMissError:
                if not self._records_missing:
                    raise
            else:
                response = record.get("response") or {}
                usage = LLMUsage.model_validate(response.get("usage") or {}).model_copy(
                    update={"cached": True, "provider": "cache", "latency_s": 0.0})
                self._log(role, usage.model, "cache", usage, started)
                return LLMResponse(text=str(response.get("text", "")), usage=usage)

        query, plan = self._route(role, msgs, max_tokens=max_tokens, structured=schema_json is not None,
                                  allow_cloud=allow_cloud)
        model = plan.local_model if plan is not None and plan.local_model else self.model_for(role)
        request = ChatRequest(model=model, messages=self._with_preamble(msgs), role=role,
                              json_schema=send_format, max_tokens=max_tokens, temperature=temperature, seed=seed,
                              think=think)
        try:
            resp, provider = await self._dispatch(request, allow_cloud, plan)
        except Exception as exc:
            self._observe(query, plan, RouteOutcome(provider="error", model=model, ok=False,
                                                    latency_s=time.perf_counter() - started,
                                                    error=str(getattr(exc, "code", "")) or type(exc).__name__))
            raise
        self._observe(query, plan, RouteOutcome(provider=provider, model=resp.usage.model or model, ok=True,
                                                latency_s=time.perf_counter() - started,
                                                input_tokens=resp.usage.input_tokens,
                                                output_tokens=resp.usage.output_tokens))
        if self.mode == "record" or (self.mode == "replay" and self._records_missing):
            self.cache.save(self.plugin, key, {
                "role": role, "prompt_version": self.prompt_version, "key_ingredients": ingredients,
                "model": resp.usage.model or request.model, "model_digest": None, "provider": provider,
                "request": {"model": request.model, "messages": request.messages, "format": send_format,
                            "options": {"temperature": temperature, "num_predict": max_tokens, "seed": seed},
                            "think": think},
                "response": {"text": resp.text, "usage": resp.usage.model_dump(mode="json")}})
        self._log(role, resp.usage.model or request.model, provider, resp.usage, started)
        return resp

    @property
    def _records_missing(self) -> bool:
        wanted = self._shared.settings.llm_record_missing
        return "all" in wanted or self.plugin in wanted

    def _cloud_permitted(self, allow_cloud: bool | None, *, legacy: bool) -> bool:
        if not self._shared.settings.cloud_ok or self.cloud_ok is False:
            return False  # global kill switch / local-only project: hard "no"
        if allow_cloud is not None:
            return allow_cloud
        return self.cloud_ok is True or not legacy

    def _cloud_allowed(self, role: str, allow_cloud: bool | None) -> bool:
        """Legacy single-provider lane (opt-in)."""
        if self._shared.cloud is None or role not in self._shared.cloud_roles:
            return False
        return self._cloud_permitted(allow_cloud, legacy=True)

    def _route(self, role: str, msgs: list[Message], *, max_tokens: int, structured: bool,
               allow_cloud: bool | None) -> tuple[RouteQuery | None, RoutePlan | None]:
        """Ask the ``llm_provider`` strategy (Sprint 11); ``(None, None)`` without one or when it fails."""
        route = self._shared.route
        if route is None:
            return None, None
        router = self._shared.router
        try:
            default_model: str | None = self.model_for(role)
        except LLMConfigError:
            default_model = None
        chars = sum(len(m.content) for m in msgs) + len(self.preamble or "")
        query = RouteQuery(role=role, plugin=self.plugin, est_tokens=int(chars / 3.5) + max_tokens,
                           max_tokens=max_tokens, structured=structured,
                           cloud_allowed=router is not None and self._cloud_permitted(allow_cloud, legacy=False),
                           default_model=default_model,
                           default_routes=tuple(router.routes_for(role)) if router is not None else (),
                           pool=router.available() if router is not None else {})
        try:
            return query, route.decide(query)
        except Exception:  # a broken router must never break a call: the role maps decide
            log.exception("llm.route.failed", plugin=self.plugin, role=role)
            return query, None

    def _observe(self, query: RouteQuery | None, plan: RoutePlan | None, outcome: RouteOutcome) -> None:
        route = self._shared.route
        if route is None or query is None:
            return
        try:
            route.observe(query, plan, outcome)
        except Exception:
            log.exception("llm.route.observe_failed", plugin=self.plugin)

    async def _dispatch(self, request: ChatRequest, allow_cloud: bool | None,
                        plan: RoutePlan | None = None) -> tuple[LLMResponse, str]:
        router = self._shared.router
        routes = plan.cloud_routes if plan is not None else None
        if routes is not None and not routes:
            pass  # the router said: no cloud for this call
        elif router is not None and (routes is not None or router.handles(request.role)):
            if self._cloud_permitted(allow_cloud, legacy=False):
                pooled = await router.chat(request, plugin=self.plugin, routes=routes)
                if pooled is not None:
                    return pooled, pooled.usage.provider
        elif (cloud := self._shared.cloud) is not None and self._cloud_allowed(request.role, allow_cloud):
            try:
                return await cloud.chat(request), cloud.name
            except (HmapError, httpx.HTTPError) as exc:
                log.warning("llm.cloud.fallback", plugin=self.plugin, role=request.role,
                            error_code=str(getattr(exc, "code", type(exc).__name__)), error=str(exc)[:200])
        if not self._shared.settings.local_models:
            if not self._cloud_permitted(allow_cloud, legacy=False):
                raise LocalModelsDisabled("this project keeps its work on local models, and local models are off on "
                                          "this server (HMAP_LOCAL_MODELS=false); allow cloud models for it")
            return await DisabledLocalProvider().chat(request), "none"
        if plan is not None and plan.local is not None:   # a routed backend serialises its own calls (scheduler)
            return await plan.local.chat(request), str(plan.local.name)
        local = self._shared.local
        async with self._shared.semaphore:
            return await local.chat(request), local.name

    def _log(self, role: str, model: str, provider: str, usage: LLMUsage, started: float, n_texts: int = 0) -> None:
        obs_metrics.llm_call(role, provider, time.perf_counter() - started, usage.input_tokens, usage.output_tokens)
        log.info("llm.call", plugin=self.plugin, mode=self.mode, role=role, model=model, provider=provider,
                 input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                 latency_s=round(time.perf_counter() - started, 4), cached=usage.cached,
                 **({"texts": n_texts} if n_texts else {}))


def _decide_text(state: dict[str, str]) -> str:
    return "\n\n".join(f"{k}:\n{v}" for k, v in state.items())


def _span_usage(span: telemetry.SpanHandle, usage: LLMUsage) -> None:
    span.update({"gen_ai.response.model": usage.model, "gen_ai.provider.name": usage.provider,
                 "gen_ai.usage.input_tokens": usage.input_tokens, "gen_ai.usage.output_tokens": usage.output_tokens,
                 "hmap.llm.cached": usage.cached, "hmap.llm.latency_s": round(usage.latency_s, 4)})


def build_llm(settings: Settings | None = None, plugin: str = "default", **kwargs: Any) -> Gateway:
    """Convenience: a gateway for ``settings`` (default: from the environment) bound to ``plugin``."""
    return Gateway(settings if settings is not None else Settings.from_env(), plugin=plugin, **kwargs)
