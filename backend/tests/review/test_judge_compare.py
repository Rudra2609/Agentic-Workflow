"""The single-vs-combined judge evaluation (29 Nov): its decision rule and a run over the calibration set."""

from hmap.agents.review.judge import JudgeAnswer
from hmap.core.config import Settings
from tests.review.eval.judge_compare import run, verdict_of
from tests.review.test_combined_judge import Combined


def result(accuracy: float, fail_as_pass: int, tokens: int, calls: int = 10) -> dict[str, float | int]:
    return {"accuracy": accuracy, "fail_as_pass": fail_as_pass, "judge_tokens": tokens, "judge_calls": calls}


def test_combined_must_be_as_accurate_as_safe_and_much_cheaper() -> None:
    single = result(0.80, 1, 10_000, 108)
    assert verdict_of(single, result(0.81, 1, 5_000, 40))["recommend"] == "combined"
    r = verdict_of(single, result(0.81, 1, 5_000, 40))
    assert (r["token_saving"], r["call_saving"], r["accuracy_delta"]) == (0.5, 0.63, 0.01)
    assert verdict_of(single, result(0.78, 1, 1_000))["recommend"] == "single"      # less accurate
    assert verdict_of(single, result(0.85, 2, 1_000))["recommend"] == "single"      # lets a FAIL pass
    assert verdict_of(single, result(0.85, 0, 7_000))["recommend"] == "single"      # only 30 % cheaper
    assert verdict_of(result(0.8, 0, 0, 0), result(0.8, 0, 0, 0))["token_saving"] == 0.0


async def test_run_scores_every_calibration_item() -> None:
    ok = JudgeAnswer(verdict="PASS", cited=["E1"])
    out = await run(Combined(0.05, ok), Settings(), "combined")
    assert out["n"] == 36 and out["mode"] == "combined" and len(out["rows"]) == 36
    assert out["style"] == "binary" and out["decider_tokens"] == 0
    with_evidence = [r for r in out["rows"] if r["by"]]
    assert with_evidence and all(r["by"] == ["decider"] and r["judge_calls"] == 0 for r in with_evidence)
    assert out["judge_calls"] == 0 and out["decided_by_decider_alone"] == len(with_evidence)
