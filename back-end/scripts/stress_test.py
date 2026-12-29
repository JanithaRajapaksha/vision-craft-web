"""Automated stress test & system resource profiler for Vision Craft Web.

Runs isolated scenarios against the local backend while capturing:
  - Client-side latency (avg, p95, max ms), throughput (req/s), status codes
  - Server-side telemetry from GET /api/v1/system/resources
    (host CPU %, process RSS / peak RSS MB, per-module CPU ms, wall ms, mem delta MB)

Usage:
  uv run --directory back-end python scripts/stress_test.py
"""
from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable, Awaitable

import httpx

BASE_URL = "http://localhost:8000"
FOUNDER_EMAIL = "janitha@visioncraft.lk"
FOUNDER_PASSWORD = "Password123!"


@dataclass
class RequestResult:
    ok: bool
    status: int
    duration_ms: float
    error: str | None = None


@dataclass
class ScenarioReport:
    name: string_name
    concurrency: int
    total_requests: int
    ok_count: int
    error_count: int
    error_rate_percent: float
    wall_time_s: float
    rps: float
    avg_ms: float
    p95_ms: float
    max_ms: float
    host_cpu_percent: float
    host_ram_used_mb: float
    host_ram_percent: float
    process_rss_mb: float
    process_peak_rss_mb: float
    total_cpu_ms: float
    top_module_name: str
    top_module_cpu_ms: float
    top_module_avg_ms: float
    top_module_mem_delta_mb: float


string_name = str


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((pct / 100.0) * len(s)) - 1))
    return s[idx]


async def reset_telemetry(client: httpx.AsyncClient) -> None:
    try:
        await client.post(f"{BASE_URL}/api/v1/system/resources/reset", timeout=10.0)
    except Exception:
        pass


async def fetch_telemetry(client: httpx.AsyncClient) -> dict[str, Any]:
    res = await client.get(f"{BASE_URL}/api/v1/system/resources", timeout=10.0)
    res.raise_for_status()
    return res.json()


async def run_scenario(
    client: httpx.AsyncClient,
    name: str,
    total_requests: int,
    concurrency: int,
    fn: Callable[[int], Awaitable[httpx.Response]],
) -> ScenarioReport:
    await reset_telemetry(client)
    # Brief settle
    await asyncio.sleep(0.2)

    sem = asyncio.Semaphore(concurrency)
    results: list[RequestResult] = []

    async def worker(idx: int) -> None:
        async with sem:
            t0 = time.perf_counter()
            try:
                res = await fn(idx)
                dt = (time.perf_counter() - t0) * 1000.0
                results.append(
                    RequestResult(
                        ok=200 <= res.status_code < 400,
                        status=res.status_code,
                        duration_ms=dt,
                    )
                )
            except Exception as exc:
                dt = (time.perf_counter() - t0) * 1000.0
                results.append(
                    RequestResult(
                        ok=False,
                        status=0,
                        duration_ms=dt,
                        error=type(exc).__name__,
                    )
                )

    t_start = time.perf_counter()
    await asyncio.gather(*(worker(i) for i in range(total_requests)))
    wall_s = time.perf_counter() - t_start

    telemetry = await fetch_telemetry(client)
    durations = [r.duration_ms for r in results]
    ok_count = sum(1 for r in results if r.ok)
    err_count = total_requests - ok_count

    modules = telemetry.get("modules", []) or []
    top_mod = max(modules, key=lambda m: m.get("total_cpu_time_ms", 0.0), default={})

    host = telemetry.get("host", {})
    proc = telemetry.get("process", {})

    return ScenarioReport(
        name=name,
        concurrency=concurrency,
        total_requests=total_requests,
        ok_count=ok_count,
        error_count=err_count,
        error_rate_percent=round((err_count / total_requests) * 100.0, 1) if total_requests else 0.0,
        wall_time_s=round(wall_s, 2),
        rps=round(total_requests / wall_s, 2) if wall_s > 0 else 0.0,
        avg_ms=round(statistics.mean(durations), 1) if durations else 0.0,
        p95_ms=round(percentile(durations, 95), 1),
        max_ms=round(max(durations), 1) if durations else 0.0,
        host_cpu_percent=round(float(host.get("cpu_load_percent", 0.0)), 1),
        host_ram_used_mb=round(float(host.get("ram_used_mb", 0.0)), 1),
        host_ram_percent=round(float(host.get("ram_used_percent", 0.0)), 1),
        process_rss_mb=round(float(proc.get("current_rss_mb", 0.0)), 1),
        process_peak_rss_mb=round(float(proc.get("peak_rss_mb", 0.0)), 1),
        total_cpu_ms=round(float(telemetry.get("total_system_cpu_time_ms", 0.0)), 1),
        top_module_name=str(top_mod.get("name", "—")),
        top_module_cpu_ms=round(float(top_mod.get("total_cpu_time_ms", 0.0)), 1),
        top_module_avg_ms=round(float(top_mod.get("avg_wall_time_ms", 0.0)), 1),
        top_module_mem_delta_mb=round(float(top_mod.get("avg_mem_delta_mb", 0.0)), 2),
    )


async def cleanup_test_artifacts() -> dict[str, int]:
    """Remove CAD models & slicing jobs created by the stress test so the DB stays clean."""
    from sqlalchemy import text
    import sys

    backend_dir = str(Path(__file__).resolve().parent.parent)
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from app.core.database import engine

    deleted: dict[str, int] = {}
    async with engine.begin() as conn:
        for table in ("slicing_jobs", "cad_models"):
            res = await conn.execute(text(f'DELETE FROM "{table}"'))
            deleted[table] = int(res.rowcount or 0)
    await engine.dispose()
    return deleted


async def main() -> None:
    limits = httpx.Limits(max_keepalive_connections=40, max_connections=60)
    async with httpx.AsyncClient(limits=limits, timeout=120.0) as client:
        # 1. Verify server is reachable
        health = await client.get(f"{BASE_URL}/api/v1/system/resources")
        health.raise_for_status()
        baseline_telem = health.json()
        print("Connected to backend:", BASE_URL)
        print(
            f"Baseline: Host CPU={baseline_telem['host']['cpu_load_percent']}% | "
            f"Host RAM={baseline_telem['host']['ram_used_mb']}/{baseline_telem['host']['ram_total_mb']} MB | "
            f"Process RSS={baseline_telem['process']['current_rss_mb']} MB"
        )

        # 2. Authenticate as founder for protected read tests
        login_res = await client.post(
            f"{BASE_URL}/api/v1/auth/login",
            json={"email": FOUNDER_EMAIL, "password": FOUNDER_PASSWORD},
        )
        login_res.raise_for_status()
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        read_endpoints = [
            "/api/v1/founders/my-summary",
            "/api/v1/commercial/orders",
            "/api/v1/commercial/quotations",
            "/api/v1/commercial/notifications",
            "/api/v1/accounting/accounts",
        ]

        reports: list[ScenarioReport] = []

        # Scenario 1: Health baseline
        reports.append(
            await run_scenario(
                client,
                "1. Baseline /health",
                total_requests=100,
                concurrency=20,
                fn=lambda _: client.get(f"{BASE_URL}/health"),
            )
        )

        # Scenario 2: Founder Dashboard / API Reads
        reports.append(
            await run_scenario(
                client,
                "2. Dashboard & API Reads",
                total_requests=60,
                concurrency=15,
                fn=lambda i: client.get(
                    f"{BASE_URL}{read_endpoints[i % len(read_endpoints)]}",
                    headers=headers,
                ),
            )
        )

        # Scenario 3: 3D Printing Slicing - 20mm @ 0.20mm (concurrency 1)
        reports.append(
            await run_scenario(
                client,
                "3. 3D Slice 20mm/0.20mm (c=1)",
                total_requests=3,
                concurrency=1,
                fn=lambda _: client.post(
                    f"{BASE_URL}/api/v1/3d-printing/sample-cube?size_mm=20.0&layer_height=0.20&infill_percentage=20&material=PLA+",
                ),
            )
        )

        # Scenario 4: 3D Printing Slicing - 20mm @ 0.20mm (concurrency 5)
        reports.append(
            await run_scenario(
                client,
                "4. 3D Slice 20mm/0.20mm (c=5)",
                total_requests=10,
                concurrency=5,
                fn=lambda _: client.post(
                    f"{BASE_URL}/api/v1/3d-printing/sample-cube?size_mm=20.0&layer_height=0.20&infill_percentage=20&material=PLA+",
                ),
            )
        )

        # Scenario 5: 3D Printing Slicing - Heavy 40mm @ 0.10mm (concurrency 3)
        reports.append(
            await run_scenario(
                client,
                "5. 3D Slice 40mm/0.10mm (c=3)",
                total_requests=6,
                concurrency=3,
                fn=lambda _: client.post(
                    f"{BASE_URL}/api/v1/3d-printing/sample-cube?size_mm=40.0&layer_height=0.10&infill_percentage=50&material=PLA+",
                ),
            )
        )

        # Scenario 6: PCB Gerber Parsing & Rendering (concurrency 1)
        reports.append(
            await run_scenario(
                client,
                "6. PCB Sample Board (c=1)",
                total_requests=3,
                concurrency=1,
                fn=lambda _: client.post(
                    f"{BASE_URL}/api/v1/pcb/sample-board?pcb_thickness_mm=1.6",
                ),
            )
        )

        # Scenario 7: PCB Gerber Parsing & Rendering (concurrency 4)
        reports.append(
            await run_scenario(
                client,
                "7. PCB Sample Board (c=4)",
                total_requests=8,
                concurrency=4,
                fn=lambda _: client.post(
                    f"{BASE_URL}/api/v1/pcb/sample-board?pcb_thickness_mm=1.6",
                ),
            )
        )

        # Scenario 8: Mixed realistic workload
        async def mixed_call(i: int) -> httpx.Response:
            mod = i % 10
            if mod == 0:
                return await client.post(
                    f"{BASE_URL}/api/v1/3d-printing/sample-cube?size_mm=25.0&layer_height=0.20&infill_percentage=20&material=PLA+",
                )
            if mod == 1:
                return await client.post(
                    f"{BASE_URL}/api/v1/pcb/sample-board?pcb_thickness_mm=1.6",
                )
            return await client.get(
                f"{BASE_URL}{read_endpoints[i % len(read_endpoints)]}",
                headers=headers,
            )

        reports.append(
            await run_scenario(
                client,
                "8. Mixed Workload (c=10)",
                total_requests=30,
                concurrency=10,
                fn=mixed_call,
            )
        )

    # Clean up generated sample CAD models & slicing jobs
    deleted = await cleanup_test_artifacts()

    output = {
        "baseline": {
            "host": baseline_telem.get("host"),
            "process": baseline_telem.get("process"),
        },
        "scenarios": [asdict(r) for r in reports],
        "cleanup_deleted": deleted,
    }
    print("\n=== STRESS_TEST_RESULTS_JSON ===")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
