"""White-box tests: the model gateway's record/replay cache, the typed ``classify`` decision and the scripted
FakeLLM used by every agent's tests (core/llm).

The cache decides whether an offline replay hits, so its failure branches (corrupt file, interrupted write, too many
files to scan) are tested directly; ``classify`` must turn loose model output (booleans, numbers, odd casing) into
one of the allowed options."""

import json
import os
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from hmap.core.llm import FakeLLM, LLMConfigError, Message
from hmap.core.llm import cache as cache_mod
from hmap.core.llm import classify as cls
from hmap.core.llm.base import ClassifyQuestion
from hmap.core.llm.fake import FakeLLMError

# ------------------------------------------------------------------ cache.py


def test_load_returns_none_for_corrupt_or_non_object_files(tmp_path: Path) -> None:
    cache = cache_mod.ReplayCache(tmp_path)
    key = "ab" + "0" * 62
    path = cache.path_for("docgen", key)
    path.parent.mkdir(parents=True)
    path.write_text("{not json")                     # branch: ValueError while parsing
    assert cache.load("docgen", key) is None
    path.write_text("[1, 2, 3]")                     # branch: valid JSON but not an object
    assert cache.load("docgen", key) is None
    path.write_text(json.dumps({"response": "ok"}))
    assert cache.load("docgen", key) == {"response": "ok"}


def test_save_removes_the_temp_file_when_the_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # branch: except BaseException -> the half-written temp file is deleted and the error re-raised
    cache = cache_mod.ReplayCache(tmp_path)

    def boom(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(cache_mod.os, "replace", boom)
    with pytest.raises(OSError, match="disk full"):
        cache.save("docgen", "cd" + "1" * 62, {"response": "x"})
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_closest_skips_bad_files_and_stops_at_the_scan_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = cache_mod.ReplayCache(tmp_path)
    assert cache.closest("docgen", {"role": "reasoner"}) is None          # branch: plug-in folder missing
    folder = tmp_path / "docgen" / "aa"
    folder.mkdir(parents=True)
    (folder / "a1.json").write_text("{broken")                              # branch: unreadable -> skipped
    good = {"key_ingredients": {"role": "reasoner", "plugin": "docgen", "temperature": 0.2}}
    (folder / "a2.json").write_text(json.dumps(good))
    (folder / "a3.json").write_text(json.dumps(good))
    (folder / "a4.json").write_text(json.dumps({"key_ingredients": {"role": "fast"}}))   # other role -> skipped
    found = cache.closest("docgen", {"role": "reasoner", "plugin": "docgen", "temperature": 0.5})
    assert found is not None and found[1] == ["temperature"]
    monkeypatch.setattr(cache_mod, "_SCAN_LIMIT", 1)                         # branch: stop after the limit
    assert cache.closest("docgen", {"role": "reasoner"}) is None


def test_describe_and_diff_ingredients() -> None:
    texts = cache_mod.embed_key_ingredients(plugin="p", texts=["a", "b"])
    assert any("2 text(s)" in line for line in cache_mod.describe_ingredients(texts))
    long_msg = [Message(role="user", content="x" * 100)]
    ing = cache_mod.key_ingredients(plugin="p", role="fast", messages=long_msg, schema=None, temperature=0.0,
                                    max_tokens=10, seed=None, think=False)
    described = "\n".join(cache_mod.describe_ingredients(ing))
    assert "schema      = none" in described and "..." in described
    other = {**ing, "messages": [*ing["messages"], {"role": "user", "content": "y"}]}
    assert cache_mod.diff_ingredients(other, ing) == ["messages (count 1 -> 2)"]
    changed = {**ing, "messages": [{"role": "user", "content": "z"}]}
    assert cache_mod.diff_ingredients(changed, ing) == ["messages[0]"]      # same count, one message differs


# ------------------------------------------------------------------ classify.py


def test_options_for_each_kind() -> None:
    assert cls.options_for(ClassifyQuestion(name="q", kind="bool")) == ["yes", "no"]
    assert cls.options_for(ClassifyQuestion(name="q", kind="score")) == ["1", "2", "3", "4", "5"]
    assert cls.options_for(ClassifyQuestion(name="q", kind="choice", options=["a", "b"])) == ["a", "b"]
    with pytest.raises(LLMConfigError, match="has no options"):
        cls.options_for(ClassifyQuestion(name="q", kind="choice"))


def test_build_schema_needs_unique_questions() -> None:
    with pytest.raises(LLMConfigError, match="at least one"):
        cls.build_schema([])
    q = ClassifyQuestion(name="dup", kind="bool")
    with pytest.raises(LLMConfigError, match="unique"):
        cls.build_schema([q, q])


def test_answers_are_normalised_and_confidence_clamped() -> None:
    questions = [ClassifyQuestion(name="ok", kind="bool"), ClassifyQuestion(name="score", kind="score"),
                 ClassifyQuestion(name="pick", kind="choice", options=["Red", "Blue"])]
    model = cls.build_schema(questions)
    parsed = model.model_validate({
        "ok": {"answer": True, "confidence": 1.7},          # bool -> "yes"; confidence clamped to 1.0
        "score": {"answer": 4, "confidence": -2},          # number -> "4"; clamped to 0.0
        "pick": {"answer": "  blue ", "confidence": 0.5},  # case and spaces ignored -> "Blue"
    })
    answers = cls.to_answers(parsed, questions)
    assert [(a.answer, a.probabilities) for a in answers] == [
        ("yes", {"yes": 1.0, "no": 0.0}), ("4", {"4": 0.0}), ("Blue", {"Blue": 0.5})]


def test_answers_outside_the_options_are_rejected() -> None:
    model = cls.build_schema([ClassifyQuestion(name="pick", kind="choice", options=["a", "b"])])
    with pytest.raises(ValidationError, match="must be one of"):
        model.model_validate({"pick": {"answer": "c", "confidence": 0.5}})
    with pytest.raises(ValidationError):
        model.model_validate({"pick": {"answer": ["a"], "confidence": "high"}})   # neither str nor number


def test_build_messages_lists_options_and_criteria() -> None:
    q = ClassifyQuestion(name="relevant", kind="bool", criteria={"yes": "about the topic", "no": "off topic"})
    msgs = cls.build_messages("  the state  ", [q])
    assert msgs[0].role == "system"
    assert "relevant (bool); options: yes | no" in msgs[1].content and "no: off topic" in msgs[1].content


# ------------------------------------------------------------------ fake.py


class Reply(BaseModel):
    value: str


async def test_fake_llm_script_validation_and_reset() -> None:
    fake = FakeLLM()
    with pytest.raises(ValueError, match="at least one reply"):
        fake.on_role("fast")                                       # branch: no replies scripted
    fake.on_vision("seen")
    await fake.read_images("look", [b"img"])
    fake.reset()                                                   # branch: resets the vision script too
    assert fake.vision_calls == [] and (await fake.read_images("again", [])).text == "seen"


async def test_fake_llm_rejects_unknown_reply_types() -> None:
    fake = FakeLLM().on_role("fast", 42)                           # an int is not a supported reply
    with pytest.raises(FakeLLMError, match="unsupported FakeLLM reply type"):
        await fake.generate("fast", [{"role": "user", "content": "hi"}])
    assert os.environ.get("HMAP_LLM_MODE", "fake") in {"fake", "replay"}


async def test_fake_llm_callable_replies_get_the_call() -> None:
    fake = FakeLLM().on_role("fast", lambda call: f"echo {call.messages[-1].content}")
    assert (await fake.generate("fast", [{"role": "user", "content": "hi"}])).text == "echo hi"
