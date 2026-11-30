"""OpenRouter keys and the combined-judge settings (29 Nov)."""

import pytest
from pydantic import ValidationError

from hmap.core.config import CLOUD_PROVIDERS, Settings, parse_cloud_role_map


def test_defaults_use_the_combined_judge() -> None:
    s = Settings()
    assert s.judge_mode == "combined" and s.decider_model == "perplexity/pplx-decider-v1.3:free"
    assert s.decider_url == "https://openrouter.ai/api/alpha/decisions"
    assert (s.decider_confidence, s.decider_second_part) == (0.7, 0.25)
    assert s.cloud_keys("openrouter") == [] and s.cloud_base_url_for("openrouter") == "https://openrouter.ai/api/v1"


def test_from_env_reads_keys_hidden_and_the_judge_settings() -> None:
    s = Settings.from_env({"HMAP_OPENROUTER_API_KEYS": "sk-or-test-1, sk-or-test-2", "HMAP_JUDGE_MODE": "combined",
                           "HMAP_DECIDER_CONFIDENCE": "0.8", "HMAP_DECIDER_SECOND_PART": "0.3",
                           "HMAP_DECIDER_MODEL": "perplexity/other", "HMAP_OPENROUTER_BASE_URL": "https://or.test/v1"})
    assert s.cloud_keys("openrouter") == ["sk-or-test-1", "sk-or-test-2"]
    assert "sk-or-test" not in repr(s) and "sk-or-test" not in str(s.model_dump())
    assert (s.judge_mode, s.decider_confidence, s.decider_second_part) == ("combined", 0.8, 0.3)
    assert s.decider_model == "perplexity/other" and s.cloud_base_url_for("openrouter") == "https://or.test/v1"


@pytest.mark.parametrize("env", [{"HMAP_JUDGE_MODE": "both"}, {"HMAP_DECIDER_CONFIDENCE": "0.5"},
                                 {"HMAP_DECIDER_CONFIDENCE": "1"}, {"HMAP_DECIDER_SECOND_PART": "0"}])
def test_invalid_judge_settings_are_refused(env: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Settings.from_env(env)


def test_openrouter_routes_are_accepted() -> None:
    assert "openrouter" in CLOUD_PROVIDERS
    assert parse_cloud_role_map("judge=openrouter:particle-ai/particle-1:free|groq:qwen/qwen3.8-27b") == {
        "judge": [("openrouter", "particle-ai/particle-1:free"), ("groq", "qwen/qwen3.8-27b")]}
