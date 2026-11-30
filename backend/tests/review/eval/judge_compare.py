"""Single vs combined review judge (29 Nov, docs/members/1/brief-and-judge-plan.md, commit 27).

Both judges decide EVERY calibration item on their own (``samples/review/calibration/items.jsonl``, 36 items with
human labels), so the comparison is the judges themselves, not the objective checks in front of them. Writes
``samples/review/eval_results/judge_compare.json``.

    uv run python -m tests.review.eval.judge_compare --mode record     # live models (team keys), answers recorded
    uv run python -m tests.review.eval.judge_compare                   # replay the recorded answers (no network)
    ... --styles binary three_way score                                 # which Decider question styles to compare

The rule for the default (``HMAP_JUDGE_MODE``): combined only if it is at least as accurate as the single judge, lets
no more FAIL items pass, and uses at least 40 % fewer judge-model (Groq) tokens. On 29 Nov the yes/no screen with the
Decider ruling (``--decider-rules``) met it: 83.3 % with 66 % fewer tokens, so ``combined`` became the default.
"""

import argparse
import asyncio
import json
from typing import Any

from hmap.agents.review.judge import Judge
from hmap.core.config import Settings
from hmap.core.judging import Style
from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion, LLMResponse
from hmap.core.llm.gateway import Gateway
from tests.review.eval.run_eval import OUT, score
from tests.review.helpers import calibration, item_of

MIN_TOKEN_SAVING = 0.40


class Metered:
    """Counts the judge model's calls and tokens; passes Decider calls through (they are free and not Groq)."""

    def __init__(self, llm: Any) -> None:
        self.llm = llm
        self.calls = self.input_tokens = self.output_tokens = 0
        self.providers: dict[str, int] = {}

    async def generate(self, *args: Any, **kwargs: Any) -> LLMResponse:
        resp: LLMResponse = await self.llm.generate(*args, **kwargs)
        self.calls += 1
        self.input_tokens += resp.usage.input_tokens
        self.output_tokens += resp.usage.output_tokens
        self.providers[resp.usage.provider or "?"] = self.providers.get(resp.usage.provider or "?", 0) + 1
        return resp

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        result: list[ClassifyAnswer] | None = await self.llm.decide(state, questions)
        return result

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens


async def run(llm: Any, settings: Settings, mode: str, style: Style = "binary",
              final: str = "judge") -> dict[str, Any]:
    items = calibration()
    metered = Metered(llm)
    decider_before = int(getattr(llm, "decide_tokens", 0))
    judge = Judge(metered, samples=settings.review_judge_samples, budget=10_000, mode=mode,
                  confidence=settings.decider_confidence, second_part=settings.decider_second_part, style=style,
                  final=final)
    pred: list[str] = []
    rows: list[dict[str, Any]] = []
    for raw in items:
        before = metered.calls
        verdict, votes, _ = await judge.verdict(item_of(raw))
        pred.append(verdict or "PARTIAL")
        rows.append({"id": raw["id"], "label": raw["label"], "verdict": verdict, "judge_calls": metered.calls - before,
                     "by": [v.by for v in votes]})
    out = score(items, pred)
    out.update({"mode": mode, "style": style if mode == "combined" else None, "final": final,
                "decider_tokens": int(getattr(llm, "decide_tokens", 0)) - decider_before,
                "judge_calls": metered.calls, "judge_tokens": metered.tokens,
                "judge_input_tokens": metered.input_tokens, "judge_output_tokens": metered.output_tokens,
                "providers": metered.providers, "decider_calls": judge.decider_calls,
                "decided_by_decider_alone": judge.decider_decided, "failed_calls": judge.failed, "rows": rows})
    return out


def verdict_of(single: dict[str, Any], combined: dict[str, Any]) -> dict[str, Any]:
    saving = 1 - combined["judge_tokens"] / single["judge_tokens"] if single["judge_tokens"] else 0.0
    ok = (combined["accuracy"] >= single["accuracy"] and combined["fail_as_pass"] <= single["fail_as_pass"]
          and saving >= MIN_TOKEN_SAVING)
    return {"token_saving": round(saving, 3), "call_saving": round(
        1 - combined["judge_calls"] / single["judge_calls"], 3) if single["judge_calls"] else 0.0,
        "accuracy_delta": round(combined["accuracy"] - single["accuracy"], 3),
        "recommend": "combined" if ok else "single",
        "rule": f"combined only if accuracy >= single, FAIL->PASS <= single and >= {MIN_TOKEN_SAVING:.0%} fewer "
                "judge-model tokens"}


async def evaluate(args: argparse.Namespace) -> dict[str, Any]:
    settings = Settings.from_env().model_copy(update={"llm_mode": args.mode})
    gw = Gateway(settings).for_plugin("review")
    runs: dict[str, dict[str, Any]] = {}
    try:
        runs["single"] = await run(gw, settings, "single")
        for style in args.styles:
            runs[f"combined_{style}"] = await run(gw, settings, "combined", style)
            if args.decider_rules:
                runs[f"combined_{style}_decider_rules"] = await run(gw, settings, "combined", style, "decider")
    finally:
        await gw.aclose()
    return {"set": "calibration (36 items, human labels)", "llm_mode": args.mode, "runs": runs,
            "results": {name: verdict_of(runs["single"], r) for name, r in runs.items() if name != "single"}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("replay", "live", "record"), default="replay")
    ap.add_argument("--name", default="judge_compare")
    ap.add_argument("--styles", nargs="+", default=["binary", "three_way", "score"],
                    choices=["binary", "three_way", "score"])
    ap.add_argument("--decider-rules", action="store_true",
                    help="also run each style with the Decider giving the final verdict after the judge explains")
    args = ap.parse_args()
    res = asyncio.run(evaluate(args))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{args.name}.json"
    path.write_text(json.dumps(res, indent=1) + "\n")
    summary = {k: {kk: r[kk] for kk in ("accuracy", "kappa", "fail_as_pass", "judge_calls", "judge_tokens",
                                        "decider_calls", "decider_tokens", "decided_by_decider_alone")}
               for k, r in res["runs"].items()}
    print(json.dumps({"runs": summary, "results": res["results"]}, indent=1))
    print("saved", path)


if __name__ == "__main__":
    main()
