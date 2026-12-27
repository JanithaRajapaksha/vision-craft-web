"""Subprocess RAM & CPU monitor using psutil (includes all child processes).

Tracks the root slicer process and all recursive child processes (important for
Flatpak wrappers such as bwrap -> orca-slicer / prusa-slicer).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import psutil


@dataclass
class ResourceSample:
    """Single point-in-time resource measurement for a process tree."""

    elapsed_s: float
    rss_mb: float
    cpu_percent: float
    process_count: int


@dataclass
class ResourceMetrics:
    """Aggregated resource consumption across a slicing run."""

    duration_s: float = 0.0
    exit_code: int | None = None
    peak_ram_mb: float = 0.0
    avg_ram_mb: float = 0.0
    min_ram_mb: float = 0.0
    cpu_percent_avg: float = 0.0
    cpu_percent_peak: float = 0.0
    peak_process_count: int = 0
    sample_count: int = 0
    samples: list[ResourceSample] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "duration_s": round(self.duration_s, 4),
            "exit_code": self.exit_code,
            "peak_ram_mb": round(self.peak_ram_mb, 3),
            "avg_ram_mb": round(self.avg_ram_mb, 3),
            "min_ram_mb": round(self.min_ram_mb, 3),
            "cpu_percent_avg": round(self.cpu_percent_avg, 2),
            "cpu_percent_peak": round(self.cpu_percent_peak, 2),
            "peak_process_count": self.peak_process_count,
            "sample_count": self.sample_count,
            "samples": [
                {
                    "elapsed_s": round(s.elapsed_s, 3),
                    "rss_mb": round(s.rss_mb, 3),
                    "cpu_percent": round(s.cpu_percent, 2),
                    "process_count": s.process_count,
                }
                for s in self.samples
            ],
        }


class ProcessTreeMonitor:
    """Background sampler measuring RSS and CPU usage of a PID and its descendants."""

    def __init__(
        self,
        pid: int,
        *,
        interval_s: float = 0.05,
        on_sample: Callable[[ResourceSample], None] | None = None,
    ) -> None:
        self.pid = pid
        self.interval_s = max(0.01, interval_s)
        self.on_sample = on_sample
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._start_time = 0.0
        self._samples: list[ResourceSample] = []
        self._cpu_seen: dict[int, psutil.Process] = {}
        self._lock = threading.Lock()

    def start(self) -> None:
        self._start_time = time.monotonic()
        # Prime psutil cpu_percent counters immediately.
        self._sample_once(prime_only=True)
        self._thread = threading.Thread(
            target=self._run, name=f"resmon-{self.pid}", daemon=True
        )
        self._thread.start()

    def stop(self, exit_code: int | None = None) -> ResourceMetrics:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        duration_s = max(0.0, time.monotonic() - self._start_time)

        with self._lock:
            samples = list(self._samples)

        if not samples:
            return ResourceMetrics(duration_s=duration_s, exit_code=exit_code)

        rams = [s.rss_mb for s in samples]
        # Skip the very first sample if CPU was 0 during priming (it already skips prime).
        cpus = [s.cpu_percent for s in samples]
        procs = [s.process_count for s in samples]

        return ResourceMetrics(
            duration_s=duration_s,
            exit_code=exit_code,
            peak_ram_mb=max(rams),
            avg_ram_mb=sum(rams) / len(rams),
            min_ram_mb=min(rams),
            cpu_percent_avg=sum(cpus) / len(cpus),
            cpu_percent_peak=max(cpus),
            peak_process_count=max(procs),
            sample_count=len(samples),
            samples=samples,
        )

    def _run(self) -> None:
        while not self._stop_event.is_set():
            sample = self._sample_once(prime_only=False)
            if sample is not None and self.on_sample is not None:
                try:
                    self.on_sample(sample)
                except Exception:
                    pass
            self._stop_event.wait(self.interval_s)

    def _sample_once(self, *, prime_only: bool) -> ResourceSample | None:
        try:
            root = psutil.Process(self.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

        tree: list[psutil.Process] = [root]
        try:
            tree.extend(root.children(recursive=True))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        total_rss_bytes = 0
        total_cpu_pct = 0.0
        alive_count = 0
        live_pids: set[int] = set()

        for proc in tree:
            pid = proc.pid
            live_pids.add(pid)
            cached = self._cpu_seen.get(pid)
            if cached is None:
                # Use the same Process object across polls so psutil computes CPU deltas.
                self._cpu_seen[pid] = proc
                cached = proc
                try:
                    cached.cpu_percent(interval=None)
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
                cpu_pct = 0.0
            else:
                try:
                    cpu_pct = cached.cpu_percent(interval=None)
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue

            try:
                mem = cached.memory_info()
                total_rss_bytes += mem.rss
                total_cpu_pct += cpu_pct
                alive_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # Prune exited child PIDs.
        stale = [pid for pid in self._cpu_seen if pid not in live_pids]
        for pid in stale:
            self._cpu_seen.pop(pid, None)

        if alive_count == 0:
            return None

        rss_mb = total_rss_bytes / (1024.0 * 1024.0)
        elapsed_s = max(0.0, time.monotonic() - self._start_time)
        sample = ResourceSample(
            elapsed_s=elapsed_s,
            rss_mb=rss_mb,
            cpu_percent=total_cpu_pct,
            process_count=alive_count,
        )
        if not prime_only:
            with self._lock:
                self._samples.append(sample)
        return sample
