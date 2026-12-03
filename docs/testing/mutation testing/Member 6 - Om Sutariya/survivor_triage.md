# Surviving Mutant Triage — Member 6 Run 4 (`97 / 908` Survived)

Generated directly from verified [`mutation_results.json`](mutation_results.json).

## Summary by Classification

| Classification | Count | Share of Survivors | Explanation |
|---|---:|---:|---|
| Equivalent / Redundant | 36 | 37.1% | Mathematically equivalent or shadowed by an earlier guard (all 27 `textual`, 5 `aggregate`, 3 `hooks`, 1 `benchmark`) |
| Logging-only argument | 2 | 2.1% | `log.info(...)` keyword value only (`hooks#32`, `hooks#33`) |
| Concurrency / Timing / Precision | 4 | 4.1% | `Semaphore(max(1, 1))`, `round(seconds, 3)`, `stub_delay_s` loop bounds |
| Defensive / Substring / Live I/O | 55 | 56.7% | `VerifyAgent` live `http_client()` / `PageStore` subpaths, `router` `getattr` fallbacks & dict `.get` values, loose substring checks |
| **TOTAL** | **97** | **100.0%** | Exact match to Run 4 output (`805 killed + 6 timeout + 97 survived = 908`, `89.3%` score) |

## Complete Per-Module Mutant Inventory (`97` Survivors)

### `textual.py` (27 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `textual#10` | 10 | `String` | `"can't" -> XX...` | Equivalent / Redundant | `NEGATIONS = frozenset({"not", "no", "never", "without", "cannot", "can't", "does` |
| `textual#11` | 10 | `String` | `"doesn't" -> XX...` | Equivalent / Redundant | `NEGATIONS = frozenset({"not", "no", "never", "without", "cannot", "can't", "does` |
| `textual#12` | 10 | `String` | `"don't" -> XX...` | Equivalent / Redundant | `NEGATIONS = frozenset({"not", "no", "never", "without", "cannot", "can't", "does` |
| `textual#13` | 10 | `String` | `"isn't" -> XX...` | Equivalent / Redundant | `NEGATIONS = frozenset({"not", "no", "never", "without", "cannot", "can't", "does` |
| `textual#14` | 10 | `String` | `"aren't" -> XX...` | Equivalent / Redundant | `NEGATIONS = frozenset({"not", "no", "never", "without", "cannot", "can't", "does` |
| `textual#15` | 11 | `String` | `"wasn't" -> XX...` | Equivalent / Redundant | `"wasn't", "won't", "none", "neither", "nor", "lacks", "unable", "impossible"})` |
| `textual#16` | 11 | `String` | `"won't" -> XX...` | Equivalent / Redundant | `"wasn't", "won't", "none", "neither", "nor", "lacks", "unable", "impossible"})` |
| `textual#40` | 15 | `String` | `'a' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#41` | 15 | `String` | `'an' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#43` | 15 | `String` | `'or' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#44` | 15 | `String` | `'of' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#45` | 15 | `String` | `'to' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#46` | 15 | `String` | `'in' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#47` | 15 | `String` | `'on' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#50` | 15 | `String` | `'is' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#54` | 15 | `String` | `'be' -> XX...` | Equivalent / Redundant | `"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are` |
| `textual#56` | 16 | `String` | `'by' -> XX...` | Equivalent / Redundant | `"by", "as", "at", "it", "its", "this", "that", "these", "those", "from", "which"` |
| `textual#57` | 16 | `String` | `'as' -> XX...` | Equivalent / Redundant | `"by", "as", "at", "it", "its", "this", "that", "these", "those", "from", "which"` |
| `textual#58` | 16 | `String` | `'at' -> XX...` | Equivalent / Redundant | `"by", "as", "at", "it", "its", "this", "that", "these", "those", "from", "which"` |
| `textual#59` | 16 | `String` | `'it' -> XX...` | Equivalent / Redundant | `"by", "as", "at", "it", "its", "this", "that", "these", "those", "from", "which"` |
| `textual#92` | 18 | `String` | `'do' -> XX...` | Equivalent / Redundant | `"their", "there", "they", "them", "has", "have", "had", "do", "does", "so", "if"` |
| `textual#94` | 18 | `String` | `'so' -> XX...` | Equivalent / Redundant | `"their", "there", "they", "them", "has", "have", "had", "do", "does", "so", "if"` |
| `textual#95` | 18 | `String` | `'if' -> XX...` | Equivalent / Redundant | `"their", "there", "they", "them", "has", "have", "had", "do", "does", "so", "if"` |
| `textual#131` | 49 | `String` | `'0' -> XX...` | Equivalent / Redundant | `return {n.rstrip("0").rstrip(".") if "." in n else n for n in out}` |
| `textual#132` | 49 | `String` | `'.' -> XX...` | Equivalent / Redundant | `return {n.rstrip("0").rstrip(".") if "." in n else n for n in out}` |
| `textual#141` | 74 | `Compare` | `>= -> >` | Equivalent / Redundant | `return ".".join(parts[-2:]) if len(parts) >= 2 else host(url)` |
| `textual#142` | 74 | `Number` | `2 -> 3` | Equivalent / Redundant | `return ".".join(parts[-2:]) if len(parts) >= 2 else host(url)` |

### `compare.py` (1 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `compare#26` | 55 | `String` | `'; ' -> XX...` | Defensive / Substring / Live I/O | `c.judgement = Judgement(label="refutes", rationale="; ".join(c.signals), by="rul` |

### `aggregate.py` (7 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `aggregate#58` | 69 | `String` | `'R1' -> XX...` | Equivalent / Redundant | `if atom.l2 is not None and atom.l2.by == "rules" and row.id != "R1":` |
| `aggregate#64` | 80 | `BoolOp` | `and -> or` | Equivalent / Redundant | `elif atom.l2 is not None and row.id in ("R3", "R4", "R5", "R6", "R7", "R8"):` |
| `aggregate#87` | 94 | `String` | `' — ' -> XX...` | Defensive / Substring / Live I/O | `return " — ".join(p for p in parts if p)` |
| `aggregate#90` | 101 | `String` | `'VERIFIED' -> XX...` | Defensive / Substring / Live I/O | `claim.confidence = (min(a.confidence for a in worthy) if worst.verdict == "VERIF` |
| `aggregate#102` | 110 | `BoolOp` | `and -> or` | Equivalent / Redundant | `if worst.verdict == "UNSUPPORTED" and worst.row in ("R1", "R3"):` |
| `aggregate#107` | 110 | `String` | `'R3' -> XX...` | Equivalent / Redundant | `if worst.verdict == "UNSUPPORTED" and worst.row in ("R1", "R3"):` |
| `aggregate#122` | 121 | `Number` | `2 -> 3` | Equivalent / Redundant | `order = {"NEEDS_MORE_RESEARCH": 0, "UNSUPPORTED": 1, "CONFLICTING": 2}` |

### `pipeline.py` (2 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `pipeline#23` | 85 | `Number` | `1 -> 2` | Concurrency / Timing / Precision | `sem = asyncio.Semaphore(max(1, deps.concurrency))` |
| `pipeline#31` | 104 | `Number` | `3 -> 4` | Concurrency / Timing / Precision | `trace.seconds = round(time.monotonic() - started, 3)` |

### `hooks.py` (5 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `hooks#30` | 60 | `String` | `'json' -> XX...` | Equivalent / Redundant | `inputs={"verify_round": round_ + 1, "follow_up_of_verification": report_ref.mode` |
| `hooks#32` | 64 | `BinOp` | `+ -> -` | Logging-only argument | `recheck=verify_id, round=round_ + 1, questions=len(questions))` |
| `hooks#33` | 64 | `Number` | `1 -> 2` | Logging-only argument | `recheck=verify_id, round=round_ + 1, questions=len(questions))` |
| `hooks#52` | 83 | `String` | `'json' -> XX...` | Equivalent / Redundant | `data={"task_id": event.aggregate_id, "report_ref": ref.model_dump(mode="json"),` |
| `hooks#53` | 84 | `String` | `'json' -> XX...` | Equivalent / Redundant | `"research_report_ref": (report.research_report_ref.model_dump(mode="json")` |

### `agent.py` (28 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `agent#3` | 51 | `Number` | `0 -> 1` | Concurrency / Timing / Precision | `delay = min(max(float(task.inputs.get("stub_delay_s") or 0), 0.0), MAX_DELAY_S)` |
| `agent#5` | 54 | `Compare` | `> -> >=` | Concurrency / Timing / Precision | `while (left := end - loop.time()) > 0:` |
| `agent#38` | 110 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `if vr is None or vt is None:` |
| `agent#42` | 116 | `BoolOp` | `and -> or` | Defensive / Substring / Live I/O | `same = (trace.research_report is None and report_ref is None) or (` |
| `agent#45` | 117 | `BoolOp` | `and -> or` | Defensive / Substring / Live I/O | `trace.research_report is not None and report_ref is not None` |
| `agent#58` | 130 | `Number` | `0 -> 1` | Defensive / Substring / Live I/O | `round=int(task.inputs.get("verify_round") or 0),` |
| `agent#61` | 134 | `String` | `'no research report among' -> XX...` | Defensive / Substring / Live I/O | `trace.notes.append("no research report among this step's inputs: nothing to veri` |
| `agent#65` | 142 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `mode = str(task.inputs.get("research_mode") or settings.research_mode)` |
| `agent#66` | 142 | `String` | `'research_mode' -> XX...` | Defensive / Substring / Live I/O | `mode = str(task.inputs.get("research_mode") or settings.research_mode)` |
| `agent#67` | 143 | `Compare` | `in -> not in` | Defensive / Substring / Live I/O | `mode = mode if mode in ("online", "cached", "local") else settings.research_mode` |
| `agent#68` | 143 | `String` | `'online' -> XX...` | Defensive / Substring / Live I/O | `mode = mode if mode in ("online", "cached", "local") else settings.research_mode` |
| `agent#69` | 143 | `String` | `'cached' -> XX...` | Defensive / Substring / Live I/O | `mode = mode if mode in ("online", "cached", "local") else settings.research_mode` |
| `agent#70` | 143 | `String` | `'local' -> XX...` | Defensive / Substring / Live I/O | `mode = mode if mode in ("online", "cached", "local") else settings.research_mode` |
| `agent#79` | 153 | `String` | `'@' -> XX...` | Defensive / Substring / Live I/O | `key = f"{q.page_artifact.artifact_id}@{q.page_artifact.version}"` |
| `agent#81` | 162 | `String` | `'pages' -> XX...` | Defensive / Substring / Live I/O | `store = PageStore([CORPUS_DIR, settings.research_cache_dir / "pages", settings.v` |
| `agent#82` | 162 | `String` | `'pages' -> XX...` | Defensive / Substring / Live I/O | `store = PageStore([CORPUS_DIR, settings.research_cache_dir / "pages", settings.v` |
| `agent#83` | 163 | `String` | `'pages' -> XX...` | Defensive / Substring / Live I/O | `write_dir=settings.verify_cache_dir / "pages")` |
| `agent#84` | 164 | `Compare` | `in -> not in` | Defensive / Substring / Live I/O | `client = None if "providers" in self.deps else http_client()` |
| `agent#85` | 164 | `String` | `'providers' -> XX...` | Defensive / Substring / Live I/O | `client = None if "providers" in self.deps else http_client()` |
| `agent#86` | 166 | `BinOp` | `* -> /` | Defensive / Substring / Live I/O | `max_bytes=int(settings.research_max_fetch_mb * 1024 * 1024))` |
| `agent#87` | 166 | `BinOp` | `* -> /` | Defensive / Substring / Live I/O | `max_bytes=int(settings.research_max_fetch_mb * 1024 * 1024))` |
| `agent#88` | 166 | `Number` | `1024 -> 1025` | Defensive / Substring / Live I/O | `max_bytes=int(settings.research_max_fetch_mb * 1024 * 1024))` |
| `agent#89` | 166 | `Number` | `1024 -> 1025` | Defensive / Substring / Live I/O | `max_bytes=int(settings.research_max_fetch_mb * 1024 * 1024))` |
| `agent#92` | 172 | `BinOp` | `* -> /` | Defensive / Substring / Live I/O | `await ctx.progress(10 + int(85 * done / max(1, total)), f"{done}/{total} claims ` |
| `agent#97` | 176 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `providers=self.deps.get("providers") or providers_for(settings, mode, store, cli` |
| `agent#98` | 176 | `String` | `'providers' -> XX...` | Defensive / Substring / Live I/O | `providers=self.deps.get("providers") or providers_for(settings, mode, store, cli` |
| `agent#99` | 177 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `lookup=self.deps.get("lookup") or lookup, layers=layers, check_cancelled=ctx.che` |
| `agent#100` | 177 | `String` | `'lookup' -> XX...` | Defensive / Substring / Live I/O | `lookup=self.deps.get("lookup") or lookup, layers=layers, check_cancelled=ctx.che` |

### `router.py` (25 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `router#8` | 44 | `Compare` | `> -> >=` | Defensive / Substring / Live I/O | `if r.artifact_type == artifact_type and (r.artifact_id not in out or r.version >` |
| `router#22` | 57 | `String` | `'verdict' -> XX...` | Defensive / Substring / Live I/O | `counts[c.get("verdict", "NEEDS_MORE_RESEARCH")] = counts.get(c.get("verdict", "N` |
| `router#23` | 57 | `String` | `'NEEDS_MORE_RESEARCH' -> XX...` | Defensive / Substring / Live I/O | `counts[c.get("verdict", "NEEDS_MORE_RESEARCH")] = counts.get(c.get("verdict", "N` |
| `router#24` | 57 | `Number` | `0 -> 1` | Defensive / Substring / Live I/O | `counts[c.get("verdict", "NEEDS_MORE_RESEARCH")] = counts.get(c.get("verdict", "N` |
| `router#47` | 58 | `Number` | `0 -> 1` | Defensive / Substring / Live I/O | `return {"task_id": trace.get("task_id"), "status": trace.get("status"), "round":` |
| `router#71` | 80 | `String` | `'policy' -> XX...` | Defensive / Substring / Live I/O | `pol = getattr(m, "policy", None)` |
| `router#72` | 81 | `String` | `'audit_sinks' -> XX...` | Defensive / Substring / Live I/O | `sinks = list(getattr(pol, "audit_sinks", [policy.AUDIT]))` |
| `router#74` | 82 | `Number` | `50 -> 51` | Defensive / Substring / Live I/O | `entries = await sinks[-1].recent(50)` |
| `router#82` | 84 | `String` | `'enforce' -> XX...` | Defensive / Substring / Live I/O | `return {"enforced": bool(getattr(pol, "enforce", True)), "table": policy.POLICY_` |
| `router#83` | 84 | `Bool` | `True -> False` | Defensive / Substring / Live I/O | `return {"enforced": bool(getattr(pol, "enforce", True)), "table": policy.POLICY_` |
| `router#91` | 89 | `Number` | `1 -> 2` | Defensive / Substring / Live I/O | `"registrations": sum(1 for e in entries if e.message_type == "agent.register")}` |
| `router#92` | 89 | `Compare` | `== -> !=` | Defensive / Substring / Live I/O | `"registrations": sum(1 for e in entries if e.message_type == "agent.register")}` |
| `router#95` | 97 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `out.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)` |
| `router#96` | 97 | `String` | `'started_at' -> XX...` | Defensive / Substring / Live I/O | `out.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)` |
| `router#105` | 110 | `String` | `'task_id' -> XX...` | Defensive / Substring / Live I/O | `out.append({"task_id": t.get("task_id"), "capability": t.get("capability"), "sta` |
| `router#106` | 110 | `String` | `'capability' -> XX...` | Defensive / Substring / Live I/O | `out.append({"task_id": t.get("task_id"), "capability": t.get("capability"), "sta` |
| `router#107` | 110 | `String` | `'state' -> XX...` | Defensive / Substring / Live I/O | `out.append({"task_id": t.get("task_id"), "capability": t.get("capability"), "sta` |
| `router#108` | 111 | `String` | `'objective' -> XX...` | Defensive / Substring / Live I/O | `"objective": t.get("objective")})` |
| `router#137` | 138 | `String` | `'json' -> XX...` | Defensive / Substring / Live I/O | `"report_artifact": report_ref.model_dump(mode="json") if report_ref else None,` |
| `router#140` | 139 | `String` | `'questions' -> XX...` | Defensive / Substring / Live I/O | `"research_questions": (research or {}).get("questions") or [],` |
| `router#144` | 151 | `BoolOp` | `or -> and` | Defensive / Substring / Live I/O | `if report_ref is None or trace_ref is None:` |
| `router#151` | 155 | `String` | `'This step had no researc' -> XX...` | Defensive / Substring / Live I/O | `raise HTTPException(status.HTTP_409_CONFLICT, detail="This step had no research ` |
| `router#152` | 157 | `Number` | `300 -> 301` | Defensive / Substring / Live I/O | `questions = [q.strip()[:300] for q in body.questions if q.strip()]` |
| `router#161` | 160 | `String` | `'.' -> XX...` | Defensive / Substring / Live I/O | `questions = [f"Is it true that {c['text'].strip().rstrip('.')}?" for c in chosen` |
| `router#165` | 161 | `Number` | `0 -> 1` | Defensive / Substring / Live I/O | `round_ = int(trace.get("round") or 0)` |

### `benchmark.py` (2 survived)

| ID | Line | Operator | Mutation | Classification | Source Statement |
|---|---:|---|---|---|---|
| `benchmark#25` | 66 | `Number` | `3 -> 4` | Equivalent / Redundant | `q.quote), 3), origin="counter") for q in item.counter]` |
| `benchmark#27` | 69 | `Bool` | `True -> False` | Defensive / Substring / Live I/O | `async def verify_item(item: Item, deps: VerifyDeps, *, use_counter: bool = True)` |
