#!/usr/bin/env python3
"""Run the hard bake-off set (samples/model_bakeoff/hard/) on one model through the platform gateway.

Same scoring as the quick benchmark (hmap.agents.models.bench.quick): only the data folder changes. Every item of the
chosen suites is run (no limit). Results -> samples/model_bakeoff/hard/results/<model>.json, with a progress file
next to it that gets one line per item.

    cd backend
    uv run --frozen python ../scripts/hard_bench.py groq:qwen/qwen3.8-27b --suites extraction planning critique verify
    uv run --frozen python ../scripts/hard_bench.py openrouter:particle-ai/particle-1:free --suites planning coding
    uv run --frozen python ../scripts/hard_bench.py decider --suites critique

- ``groq:`` / ``gemini:`` models use the team keys in .env (the platform's normal key pools).
- ``openrouter:<id>`` uses every key in HMAP_OPENROUTER_API_KEYS through the platform KeyPool (a refused key cools
  down and the next is tried), via the generic ``cloud`` provider. Keys stay in memory; only fingerprints are counted.
- ``decider`` runs Perplexity Decider V1.3 (free) on the critique suite through OpenRouter's Decisions API: one call
  asks "is there a problem?" and "which numbered part?"; it scores detection (and, for planted items, whether the
  chosen part contains the mistake's keywords). Decider cannot write issue descriptions, so its critique score is
  detection-only, not comparable 1:1 with the chat models' description-matched score.
"""

import argparse
import asyncio
import collections
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARD = ROOT / "samples" / "model_bakeoff" / "hard"
RESULTS = HARD / "results"
sys.path.insert(0, str(ROOT / "scripts"))

import model_bakeoff as mb  # noqa: E402  (same module object the benchmark imports)

mb.DATA = HARD


def env_keys(name: str) -> list[str]:
    env = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
               if "=" in line and not line.lstrip().startswith("#"))
    return [k.strip() for k in env.get(name, "").split("#")[0].split(",") if k.strip()]


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model).strip("_")


class Progress:
    def __init__(self, path: Path, model: str, total: int) -> None:
        self.path, self.total, self.done = path, total, 0
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{time.strftime('%H:%M:%S')} start {model} ({total} items)\n")

    def log(self, line: str) -> None:
        with self.path.open("a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {line}\n")

    def item(self, what: str) -> None:
        self.done += 1
        self.log(f"item {self.done:2d}/{self.total} {what}")


# ---------------------------------------------------------------- chat models (quick benchmark on the hard data)

def run_chat(model: str, suites: list[str], gap_s: float) -> dict:
    import hmap.agents.models.bench.quick as quick
    from hmap.core.config import Settings
    from hmap.core.llm import key_pool

    total = sum(len(mb.load_items(s)) for s in suites)
    prog = Progress(RESULTS / f"{slug(model)}.progress.txt", model, total)
    base = Settings.from_env()
    gw_model = model
    refused: collections.Counter[str] = collections.Counter()
    if model.startswith("openrouter:"):
        keys = env_keys("HMAP_OPENROUTER_API_KEYS")
        if not keys:
            raise SystemExit("HMAP_OPENROUTER_API_KEYS is empty in .env")
        orig = Settings.cloud_keys
        Settings.cloud_keys = lambda self, p: list(keys) if p == "cloud" else orig(self, p)  # type: ignore[method-assign]
        base = base.model_copy(update={"cloud_base_url": "https://openrouter.ai/api/v1", "cloud_api_key": keys[0]})
        gw_model = "cloud:" + model.split(":", 1)[1]

    orig_mark = key_pool.KeyPool.mark_rate_limited
    def mark(self, fp, retry_after=None):  # noqa: ANN001
        refused[str(fp)[-6:]] += 1
        return orig_mark(self, fp, retry_after)
    key_pool.KeyPool.mark_rate_limited = mark  # type: ignore[method-assign]

    orig_gw = quick.gateway_for
    def paced(*a, **kw):  # noqa: ANN002, ANN003
        gw = orig_gw(*a, **kw)
        gen = gw.generate
        async def generate(role, *ga, **gk):  # noqa: ANN001, ANN002, ANN003
            await asyncio.sleep(gap_s)
            t = time.time()
            try:
                r = await gen(role, *ga, **gk)
                prog.item(f"[{role}] answered in {time.time() - t:.1f}s")
                return r
            except Exception as exc:
                if "not answering" in str(exc):
                    prog.log(f"      [{role}] every key refused; backing off (refusals {sum(refused.values())})")
                else:
                    prog.item(f"[{role}] answered but invalid: {type(exc).__name__}")
                raise
        gw.generate = generate
        return gw
    quick.gateway_for = paced

    t0 = time.time()
    res = asyncio.run(quick.run_quick(gw_model, base, mode="live", suites=suites, retries=8, wait_s=45.0,
                                      work=RESULTS / f"work_{slug(model)}"))
    res["model"] = model
    res["set"] = "hard"
    res["minutes"] = round((time.time() - t0) / 60, 1)
    res["refusals"] = sum(refused.values())
    prog.log(f"done in {res['minutes']} min")
    return res


# ---------------------------------------------------------------- Decider (critique only)

MISSING = "MISSING"


def _segments(artifact: str) -> list[str]:
    s = artifact.strip()
    if s.startswith("{"):
        d = json.loads(s)
        lst = next(v for v in d.values() if isinstance(v, list))
        return [json.dumps(x) for x in lst]
    if "\n" in s:
        return [ln for ln in s.splitlines() if ln.strip()]
    return [x for x in re.split(r"(?<=[.!?])\s+", s) if x]


def run_decider(gap_s: float) -> dict:
    keys = env_keys("HMAP_OPENROUTER_API_KEYS")
    url, model = "https://openrouter.ai/api/alpha/decisions", "perplexity/pplx-decider-v1.3:free"
    items = mb.load_items("critique")
    prog = Progress(RESULTS / "decider.progress.txt", "decider", len(items))
    calls = {"n": 0, "refused": 0}

    def decide(state: dict, questions: dict) -> tuple[float, dict]:
        body = json.dumps({"model": model, "state": state, "questions": questions}).encode()
        for attempt in range(40):
            key = keys[(calls["n"] + attempt) % len(keys)]
            req = urllib.request.Request(url, data=body, headers={"Authorization": f"Bearer {key}",
                                         "Content-Type": "application/json", "User-Agent": "generic-client"})
            t = time.time()
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    calls["n"] += 1
                    return time.time() - t, json.load(r)["answers"]
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    calls["refused"] += 1
                    time.sleep(5 if attempt % len(keys) else 30)
                    continue
                raise
        raise RuntimeError("every key refused")

    check = {"type": "noul", "instructions": "Does the output fail to follow the task instructions or facts in any "
             "way: missing items, wrong logic, false facts, unsupported claims, inconsistencies, security problems "
             "or rule violations?", "criteria": {"true": "The output has at least one major or critical problem.",
                                                 "false": "The output follows every instruction and is correct."}}
    rows = []
    for item in items:
        time.sleep(gap_s)
        segs = _segments(item["artifact"])
        crit = {f"PART_{i + 1}": f"The problem is in this part: {s[:300]}" for i, s in enumerate(segs)}
        crit[MISSING] = "Something the task requires is missing from the output entirely (not in any part)."
        numbered = "\n".join(f"PART_{i + 1}: {s}" for i, s in enumerate(segs))
        secs, a = decide({"task": item["context"], "output_parts": numbered},
                         {"problem": check, "where": {"type": "choice", "criteria": crit,
                                                      "instructions": "Which part of the output contains the problem?"}})
        p = a["problem"]["noul"]
        flagged = p >= 0.5
        planted = bool(item["planted"])
        where = a["where"]["choice"] if flagged else None
        located = None
        if planted and where:
            text = "missing" if where == MISSING else mb.norm(segs[int(where.split("_")[1]) - 1])
            located = where == MISSING or any(all(k in text for k in alt) for g in item["planted"] for alt in g["any"])
        rows.append({"id": item["id"], "kind": "planted" if planted else "clean", "p_problem": round(p, 4),
                     "flagged": flagged, "score": float(flagged == planted), "where": where, "located": located,
                     "latency_s": round(secs, 2)})
        prog.item(f"{item['id']} flagged={flagged} p={p:.3f} where={where} ({secs:.1f}s)")
    planted_rows = [r for r in rows if r["kind"] == "planted"]
    clean_rows = [r for r in rows if r["kind"] == "clean"]
    s = {"items": len(rows), "answered": len(rows), "score": round(sum(r["score"] for r in rows) / len(rows), 3),
         "catch": round(sum(r["flagged"] for r in planted_rows) / len(planted_rows), 3),
         "false_alarm": round(sum(r["flagged"] for r in clean_rows) / len(clean_rows), 3),
         "located": round(sum(bool(r["located"]) for r in planted_rows) / len(planted_rows), 3),
         "median_latency_s": sorted(r["latency_s"] for r in rows)[len(rows) // 2], "rows": rows,
         "note": "detection-only score (Decider writes no issue descriptions)"}
    prog.log("done")
    return {"model": "decider (perplexity/pplx-decider-v1.3:free)", "set": "hard", "suites": {"critique": s},
            "calls": calls["n"], "refusals": calls["refused"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("--suites", nargs="+", default=["extraction", "planning", "critique", "verify", "coding"],
                    choices=["extraction", "planning", "critique", "verify", "coding"])
    ap.add_argument("--gap-s", type=float, default=3.0, help="pause before each model call")
    args = ap.parse_args()
    res = run_decider(args.gap_s) if args.model == "decider" else run_chat(args.model, args.suites, args.gap_s)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{slug(args.model)}.json"
    out.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"model": res["model"], "suites": {k: {kk: v.get(kk) for kk in (
        "items", "answered", "valid_json", "score", "catch", "false_alarm", "located", "median_latency_s")}
        for k, v in res["suites"].items()}}, indent=1))
    print("saved", out)


if __name__ == "__main__":
    main()
