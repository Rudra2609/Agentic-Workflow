"""Stands in for Ollama when local models are off (``HMAP_LOCAL_MODELS=false``, a laptop hosting the team with cloud
keys only): nothing ever connects to a local model server, and every call fails at once with a clear error."""

from hmap.core.llm.base import LLMResponse
from hmap.core.llm.errors import CloudBusy, LocalModelsDisabled
from hmap.core.llm.providers.base import ChatRequest


class DisabledLocalProvider:
    name = "none"

    async def chat(self, request: ChatRequest) -> LLMResponse:
        raise CloudBusy("every cloud model is busy or failing and local models are off on this server "
                        "(HMAP_LOCAL_MODELS=false); the step will be retried")

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise LocalModelsDisabled("no embedding model: local models are off on this server (HMAP_LOCAL_MODELS=false)")

    async def aclose(self) -> None:
        return None
