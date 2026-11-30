"""Perplexity Decider client and ``Gateway.decide`` (29 Nov). MockTransport only: no network, fake keys."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from structlog.testing import capture_logs

from hmap.core.config import Settings
from hmap.core.llm.base import ClassifyQuestion
from hmap.core.llm.decider import DeciderClient, from_api_answer, to_api_question
from hmap.core.llm.gateway import Gateway
from hmap.core.llm.key_pool import KeyPool

KEYS = ["sk-or-test-1", "sk-or-test-2"]
ISSUE = ClassifyQuestion(name="issue", kind="bool", instructions="Is the requirement unmet?",
                         criteria={"yes": "not met", "no": "met"})
WHERE = ClassifyQuestion(name="where", kind="choice", options=["PART_1", "PART_2", "MISSING"],
                         criteria={"PART_1": "test failed", "MISSING": "nothing shows it"})
STATE = {"requirement": "R1: 10 clients", "evidence": "PART_1: test failed\nPART_2: docs ok"}
GOOD = {"answers": {"issue": {"type": "noul", "noul": 0.91},
                    "where": {"type": "choice", "choice": "PART_1", "confidence": 0.8,
                              "probabilities": {"PART_1": 0.8, "PART_2": 0.15, "MISSING": 0.05}}},
        "usage": {"input_tokens": 120, "output_tokens": 1}}


class FakeDecisions:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.script: dict[str, list[Any]] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = request.headers["authorization"].removeprefix("Bearer ")
        steps = self.script.get(key, [GOOD])
        step = steps.pop(0) if len(steps) > 1 else steps[0]
        if step == "conn":
            raise httpx.ConnectError("down", request=request)
        if isinstance(step, int):
            return httpx.Response(step, headers={"retry-after": "30"}, text=f"refused for {key}")
        return httpx.Response(200, json=step)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))

    @property
    def keys(self) -> list[str]:
        return [r.headers["authorization"].removeprefix("Bearer ") for r in self.requests]


def make(fake: FakeDecisions, keys: list[str] = KEYS) -> DeciderClient:
    return DeciderClient("https://openrouter.ai/api/alpha/decisions", "perplexity/pplx-decider-v1.3:free",
                         KeyPool("openrouter", keys), fake.client())


def test_question_mapping() -> None:
    assert to_api_question(ISSUE) == {"type": "noul", "instructions": "Is the requirement unmet?",
                                      "criteria": {"true": "not met", "false": "met"}}
    assert to_api_question(WHERE)["criteria"] == {"PART_1": "test failed", "PART_2": "PART_2",
                                                  "MISSING": "nothing shows it"}
    score = to_api_question(ClassifyQuestion(name="s", kind="score", options=["0", "1", "2"],
                                             criteria={"0": "none", "2": "all"}))
    assert score == {"type": "score", "instructions": "s", "criteria": ["none", "1", "all"]}   # lowest first
    assert to_api_question(ClassifyQuestion(name="d", kind="score"))["criteria"] == ["1", "2", "3", "4", "5"]
    with pytest.raises(ValueError):
        to_api_question(ClassifyQuestion(name="c", kind="choice"))


def test_score_answer_maps_level_indexes_to_labels() -> None:
    q = ClassifyQuestion(name="met", kind="score", options=["0", "1", "2", "3", "4"])
    a = from_api_answer(q, {"type": "score", "score": 1.83, "probabilities": {
        "0": 0.02, "1": 0.23, "2": 0.66, "3": 0.09, "4": 0.0, "9": 0.5, "x": 0.1, "3b": True}})
    assert a is not None and a.answer == "2" and a.probabilities == {"0": 0.02, "1": 0.23, "2": 0.66, "3": 0.09,
                                                                      "4": 0.0}
    assert from_api_answer(q, {"score": 2.0}) is None and from_api_answer(q, {"probabilities": {"9": 1.0}}) is None


def test_answer_parsing() -> None:
    a = from_api_answer(ISSUE, {"noul": 0.25})
    assert a is not None and a.answer == "no" and a.probabilities == {"yes": 0.25, "no": 0.75}
    assert from_api_answer(ISSUE, {"noul": 1.7}).probabilities["yes"] == 1.0          # type: ignore[union-attr]
    w = from_api_answer(WHERE, GOOD["answers"]["where"])
    assert w is not None and w.answer == "PART_1" and w.probabilities["PART_2"] == 0.15
    for bad in ({"refusal": "cannot"}, {"noul": True}, {"noul": "high"}, "x", None):
        assert from_api_answer(ISSUE, bad) is None
    assert from_api_answer(WHERE, {"choice": "PART_9"}) is None
    assert from_api_answer(WHERE, {"choice": "MISSING"}).probabilities == {"MISSING": 1.0}  # type: ignore[union-attr]


async def test_decide_sends_one_typed_request() -> None:
    fake = FakeDecisions()
    answers = await make(fake).decide(STATE, [ISSUE, WHERE])
    assert answers is not None and [(a.name, a.answer) for a in answers] == [("issue", "yes"), ("where", "PART_1")]
    body = json.loads(fake.requests[0].content)
    assert body["model"] == "perplexity/pplx-decider-v1.3:free" and body["state"] == STATE
    assert body["questions"]["issue"]["type"] == "noul" and body["questions"]["where"]["type"] == "choice"
    assert await make(fake).decide(STATE, []) == []


async def test_429_cools_the_key_and_the_next_key_answers() -> None:
    fake = FakeDecisions()
    fake.script[KEYS[0]] = [429]
    client = make(fake)
    with capture_logs() as logs:
        answers = await client.decide(STATE, [ISSUE])
    assert answers is not None and fake.keys == KEYS and client.refused == 1
    assert client.pool.available() == 1
    assert not any(k in json.dumps(logs, default=str) for k in KEYS)             # fingerprints only


@pytest.mark.parametrize(("script", "expected_keys"), [
    ({KEYS[0]: [401], KEYS[1]: [403]}, KEYS),         # both disabled -> nothing answers
    ({KEYS[0]: [400]}, [KEYS[0]]),                    # the model cannot serve it: no point trying another key
    ({KEYS[0]: ["conn"], KEYS[1]: [503]}, KEYS),
    ({KEYS[0]: [{"answers": {"issue": {"refusal": "no"}}}]}, [KEYS[0]]),
    ({KEYS[0]: [{"answers": "not a dict"}]}, [KEYS[0]]),
])
async def test_failures_return_none(script: dict[str, list[Any]], expected_keys: list[str]) -> None:
    fake = FakeDecisions()
    fake.script.update(script)
    assert await make(fake).decide(STATE, [ISSUE]) is None
    assert fake.keys == expected_keys


async def test_no_keys_means_no_client() -> None:
    assert DeciderClient.from_settings(Settings()) is None
    built = DeciderClient.from_settings(Settings(openrouter_api_keys=KEYS))
    assert built is not None and "sk-or" not in repr(built)
    await built.aclose()


def gateway(tmp_path: Path, mode: str, **kw: Any) -> Gateway:
    s = Settings(llm_mode=mode, llm_cache_dir=tmp_path, **kw)  # type: ignore[arg-type]
    return Gateway(s, plugin="review")


async def test_record_then_replay_and_a_replay_miss(tmp_path: Path) -> None:
    fake = FakeDecisions()
    rec = gateway(tmp_path, "record")
    rec._shared.decider = make(fake)
    first = await rec.decide(STATE, [ISSUE, WHERE])
    assert first is not None and len(fake.requests) == 1
    saved = json.loads(next(tmp_path.rglob("*.json")).read_text())
    assert saved["role"] == "decide" and saved["provider"] == "openrouter"
    assert not any(k in json.dumps(saved) for k in KEYS)
    replay = gateway(tmp_path, "replay")
    assert await replay.decide(STATE, [ISSUE, WHERE]) == first
    assert await replay.decide({"other": "state"}, [ISSUE]) is None              # miss -> caller's fallback
    assert len(fake.requests) == 1


async def test_fake_mode_local_only_and_no_keys(tmp_path: Path) -> None:
    fake_answers = await gateway(tmp_path, "fake").decide(STATE, [ISSUE])
    assert fake_answers is not None and fake_answers[0].name == "issue"
    live = gateway(tmp_path, "live")
    assert live._shared.decider is None and await live.decide(STATE, [ISSUE]) is None
    keyed = gateway(tmp_path, "live", openrouter_api_keys=KEYS)
    keyed._shared.decider = make(FakeDecisions())
    assert await keyed.local_only().decide(STATE, [ISSUE]) is None              # a local-only project
    assert await keyed.decide(STATE, [ISSUE]) is not None
    off = gateway(tmp_path, "live", openrouter_api_keys=KEYS, cloud_ok=False)
    assert await off.decide(STATE, [ISSUE]) is None                             # HMAP_CLOUD_OK=false
    await keyed.aclose()


def test_classify_prompt_shows_instructions_only_when_set() -> None:
    from hmap.core.llm.classify import build_messages

    plain = ClassifyQuestion(name="q", kind="bool")
    assert "question:" not in build_messages("s", [plain])[1].content
    assert "    question: Is the requirement unmet?" in build_messages("s", [ISSUE])[1].content
