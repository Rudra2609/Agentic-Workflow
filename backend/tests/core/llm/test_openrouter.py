"""OpenRouter as a cloud provider of the team key pool (29 Nov). MockTransport only: no network, fake keys."""

import json

import pytest

from hmap.core.config import Settings
from hmap.core.llm.cloud import CloudRouter

from .conftest import FakeOllamaServer
from .test_key_pool import FakeClock, FakeCloud, make_gateway


@pytest.fixture
def cloud() -> FakeCloud:
    return FakeCloud()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


OR_KEYS = ["sk-or-test-1", "sk-or-test-2"]
OR_URL = "https://openrouter.ai/api/v1/chat/completions"


def or_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={
        "openrouter_api_keys": Settings(openrouter_api_keys=OR_KEYS).openrouter_api_keys,
        "groq_api_keys": Settings(groq_api_keys=["gsk_test_1"]).groq_api_keys,
        "cloud_role_map": {"fast": [("openrouter", "particle-ai/particle-1:free"), ("groq", "openai/gpt-oss-20b")]}})


async def test_openrouter_route_uses_its_own_pool_json_mode_and_seed(settings: Settings, server: FakeOllamaServer,
                                                                     cloud: FakeCloud, clock: FakeClock) -> None:
    gw = make_gateway(or_settings(settings), server, cloud, clock)
    resp = await gw.generate("fast", [{"role": "user", "content": "hi"}], seed=3)
    assert resp.usage.provider == "openrouter" and resp.text == "cloud:openrouter.ai"
    req = cloud.requests[0]
    assert str(req.url) == OR_URL and req.headers["authorization"] == "Bearer sk-or-test-1"
    body = json.loads(req.content)
    assert body["model"] == "particle-ai/particle-1:free" and body["seed"] == 3


async def test_refused_openrouter_keys_cool_down_then_the_next_provider_answers(
        settings: Settings, server: FakeOllamaServer, cloud: FakeCloud, clock: FakeClock) -> None:
    for key in OR_KEYS:
        cloud.script[key] = [(429, "30")]
    gw = make_gateway(or_settings(settings), server, cloud, clock)
    resp = await gw.generate("fast", [{"role": "user", "content": "hi"}])
    assert resp.usage.provider == "groq"
    assert cloud.keys_used == [*OR_KEYS, "gsk_test_1"]
    router = gw.cloud_router
    assert router is not None and router.available()["openrouter"] == 0


def test_openrouter_without_keys_is_skipped(settings: Settings) -> None:
    s = settings.model_copy(update={"cloud_role_map": {"fast": [("openrouter", "m")]}})
    assert CloudRouter.from_settings(s) is None
