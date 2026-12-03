"""Load test for the API (non-functional testing): many simulated users at once, response times and errors.

    uv --project backend run python scripts/load_test.py [--base http://127.0.0.1:8000] [--users 20] [--seconds 30]
                                                         [--out docs/testing/results/load-test.json]

What it does:
1. signs in one local test account (registers it on first use; it never uses a real person's account);
2. creates one project so the read endpoints have data;
3. runs ``--users`` concurrent virtual users for ``--seconds``; each loops over the requests the dashboard makes
   while a person looks at a project (health, project list, project detail, tasks, artifacts, agents);
4. then a short burst of ``--users`` concurrent project creations (the heaviest write);
5. prints, and saves as JSON, the request count, throughput, error rate and p50 / p95 / p99 / max latency per
   endpoint.

The test account and password are local test values (the same kind as samples/demo/README.md). Needs the API
running (``make demo`` / ``make demo-replay`` or ``make api``); no model or key is used.
"""

import argparse
import asyncio
import json
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx

EMAIL = "loadtest@example.test"
PASSWORD = "Quiet-harbor-lantern-7731"


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = min(len(ordered) - 1, max(0, round(p / 100 * (len(ordered) - 1))))
    return ordered[k]


async def sign_in(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    if r.status_code != 200:
        r = await client.post("/api/auth/register", json={"name": "Load Test", "email": EMAIL, "password": PASSWORD})
        r.raise_for_status()
    client.headers["X-CSRF-Token"] = client.cookies.get("hmap_csrf", "")


async def timed(client: httpx.AsyncClient, stats: dict[str, list[float]], errors: dict[str, int], name: str,
                method: str, path: str, **kw: Any) -> httpx.Response | None:
    t0 = time.perf_counter()
    try:
        r = await client.request(method, path, **kw)
    except httpx.HTTPError:
        errors[name] += 1
        return None
    stats[name].append((time.perf_counter() - t0) * 1000)
    if r.status_code >= 400:
        errors[name] += 1
    return r


async def reader(client: httpx.AsyncClient, project_id: str, stop_at: float, stats: dict[str, list[float]],
                 errors: dict[str, int]) -> None:
    routes = [("health", "/api/health"), ("projects.list", "/api/projects"),
              ("project.detail", f"/api/projects/{project_id}"), ("project.tasks", f"/api/projects/{project_id}/tasks"),
              ("project.artifacts", f"/api/projects/{project_id}/artifacts"), ("agents", "/api/agents")]
    while time.perf_counter() < stop_at:
        for name, path in routes:
            await timed(client, stats, errors, name, "GET", path)


def summary(stats: dict[str, list[float]], errors: dict[str, int], seconds: float) -> dict[str, Any]:
    rows = {}
    for name in sorted(stats.keys() | errors.keys()):
        lat = stats.get(name, [])
        n = len(lat) + (errors.get(name, 0) if not lat else 0)
        rows[name] = {"requests": n, "errors": errors.get(name, 0),
                      "p50_ms": round(pct(lat, 50), 1), "p95_ms": round(pct(lat, 95), 1),
                      "p99_ms": round(pct(lat, 99), 1), "max_ms": round(max(lat, default=0), 1),
                      "mean_ms": round(statistics.fmean(lat), 1) if lat else 0.0}
    total = sum(len(v) for v in stats.values())
    all_lat = [x for v in stats.values() for x in v]
    return {"requests": total, "errors": sum(errors.values()), "seconds": round(seconds, 1),
            "throughput_rps": round(total / seconds, 1) if seconds else 0.0,
            "error_rate_pct": round(100 * sum(errors.values()) / max(total, 1), 2),
            "p50_ms": round(pct(all_lat, 50), 1), "p95_ms": round(pct(all_lat, 95), 1),
            "p99_ms": round(pct(all_lat, 99), 1), "endpoints": rows}


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    limits = httpx.Limits(max_connections=args.users * 2, max_keepalive_connections=args.users * 2)
    async with httpx.AsyncClient(base_url=args.base, timeout=30, limits=limits) as client:
        await sign_in(client)
        r = await client.post("/api/projects", json={"name": "Load test project", "auto_approve": True})
        r.raise_for_status()
        project_id = r.json()["project_id"]

        stats: dict[str, list[float]] = defaultdict(list)
        errors: dict[str, int] = defaultdict(int)
        t0 = time.perf_counter()
        stop_at = t0 + args.seconds
        await asyncio.gather(*(reader(client, project_id, stop_at, stats, errors) for _ in range(args.users)))
        read = summary(stats, errors, time.perf_counter() - t0)

        w_stats: dict[str, list[float]] = defaultdict(list)
        w_errors: dict[str, int] = defaultdict(int)
        t1 = time.perf_counter()
        await asyncio.gather(*(timed(client, w_stats, w_errors, "projects.create", "POST", "/api/projects",
                                     json={"name": f"Load test burst {i}", "auto_approve": True})
                               for i in range(args.users)))
        write = summary(w_stats, w_errors, time.perf_counter() - t1)

    result = {"base": args.base, "users": args.users, "read_phase": read, "write_burst": write}
    print(json.dumps(result, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
