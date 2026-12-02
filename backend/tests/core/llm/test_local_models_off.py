"""HMAP_LOCAL_MODELS=false (2026-12-01): a laptop hosting the team uses cloud keys only and never calls Ollama."""

import pytest

from hmap.core.config import Settings
from hmap.core.errors import ModelTransientError
from hmap.core.llm import CloudRouter, Gateway, OllamaProvider
from hmap.core.llm.errors import CloudBusy, LocalModelsDisabled

from .conftest import FakeOllamaServer
from .test_key_pool import GEMINI_KEYS, GROQ_KEYS, MSG, FakeClock, FakeCloud


def off(s: Settings) -> Settings:
    return s.model_copy(update={"local_models": False})


def gateway(s: Settings, server: FakeOllamaServer, cloud: FakeCloud) -> Gateway:
    router = CloudRouter.from_settings(s, client=cloud.client(), clock=FakeClock())
    return Gateway(s, local=OllamaProvider(s.ollama_base_url, server.client()), cloud_router=router)


@pytest.fixture
def pool_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={
        "groq_api_keys": Settings(groq_api_keys=GROQ_KEYS).groq_api_keys,
        "gemini_api_keys": Settings(gemini_api_keys=GEMINI_KEYS).gemini_api_keys,
        "cloud_role_map": {"coder": [("groq", "llama-x"), ("gemini", "gemini-x")]}})


@pytest.fixture
def cloud() -> FakeCloud:
    return FakeCloud()


def test_setting_from_environment() -> None:
    assert Settings.from_env({}).local_models is True
    assert Settings.from_env({"HMAP_LOCAL_MODELS": "false"}).local_models is False
    assert Settings.from_env({"HMAP_LOCAL_MODELS": "on"}).local_models is True


async def test_cloud_answers_as_usual(pool_settings: Settings, server: FakeOllamaServer, cloud: FakeCloud) -> None:
    resp = await gateway(off(pool_settings), server, cloud).generate("coder", MSG)
    assert resp.text == "cloud:api.groq.com" and server.requests == []


async def test_busy_cloud_is_a_retryable_error_not_ollama(pool_settings: Settings, server: FakeOllamaServer,
                                                          cloud: FakeCloud) -> None:
    for key in [*GROQ_KEYS, *GEMINI_KEYS]:
        cloud.script[key] = [(429, "60")]
    with pytest.raises(CloudBusy) as exc:
        await gateway(off(pool_settings), server, cloud).generate("coder", MSG)
    assert isinstance(exc.value, ModelTransientError) and "HMAP_LOCAL_MODELS=false" in str(exc.value)
    assert server.requests == []                                       # Ollama is never asked


async def test_roles_without_cloud_routes_and_embeddings_fail_fast(pool_settings: Settings, server: FakeOllamaServer,
                                                                   cloud: FakeCloud) -> None:
    gw = gateway(off(pool_settings), server, cloud)
    with pytest.raises(CloudBusy):
        await gw.generate("reasoner", MSG)                             # not in this test's cloud map
    with pytest.raises(LocalModelsDisabled):
        await gw.embed(["hello"])                                      # research falls back to keyword search
    assert server.requests == [] and cloud.requests == []


async def test_local_only_project_gets_a_clear_non_retryable_error(pool_settings: Settings,
                                                                   server: FakeOllamaServer, cloud: FakeCloud) -> None:
    local_only = gateway(off(pool_settings), server, cloud).for_plugin("private", cloud_ok=False)
    with pytest.raises(LocalModelsDisabled, match="allow cloud models"):
        await local_only.generate("coder", MSG)
    assert server.requests == [] and cloud.requests == []


async def test_default_still_falls_back_to_local(pool_settings: Settings, server: FakeOllamaServer,
                                                 cloud: FakeCloud) -> None:
    for key in [*GROQ_KEYS, *GEMINI_KEYS]:
        cloud.script[key] = [(429, "60")]
    resp = await gateway(pool_settings, server, cloud).generate("coder", MSG)
    assert resp.usage.provider == "ollama" and "/api/chat" in server.paths()
