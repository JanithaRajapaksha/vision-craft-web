"""Abstract base class and shared subprocess runner for slicing engines."""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.monitoring.resource_monitor import (
    ProcessTreeMonitor,
    ResourceMetrics,
    ResourceSample,
)

FLATPAK_PREFIX = "flatpak:"


def build_base_command(executable: str, flatpak_command: str | None = None) -> list[str]:
    """Translate an executable specifier (path or 'flatpak:<app-id>') into argv."""
    exe = executable.strip()
    if exe.startswith(FLATPAK_PREFIX):
        app_id = exe[len(FLATPAK_PREFIX) :].strip()
        cmd = ["flatpak", "run"]
        if flatpak_command:
            cmd.append(f"--command={flatpak_command}")
        cmd.append(app_id)
        return cmd
    return [exe]


def kill_process_group(proc: subprocess.Popen[str], grace_s: float = 2.0) -> None:
    """Terminate a subprocess and all its children via process group signals."""
    if proc.poll() is not None:
        return
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.terminate()
        except OSError:
            return
    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.05)
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


@dataclass
class SlicerRunRequest:
    """Inputs for a single slicing engine execution."""

    model_path: Path
    output_dir: Path
    executable: str
    printer_profile: Path | None = None
    filament_profile: Path | None = None
    process_profile: Path | None = None
    # Named preset mode (primarily for PrusaSlicer --printer-profile etc.)
    printer_preset_name: str | None = None
    filament_preset_name: str | None = None
    process_preset_name: str | None = None
    datadir: Path | None = None
    custom_settings: dict[str, Any] = field(default_factory=dict)
    timeout_s: float = 300.0
    cancel_event: threading.Event | None = None
    on_resource_sample: Callable[[ResourceSample], None] | None = None
    on_status: Callable[[str], None] | None = None


@dataclass
class SlicerRunResult:
    """Outputs and diagnostics from a single slicing engine execution."""

    engine_id: str
    engine_name: str
    success: bool
    cancelled: bool = False
    timed_out: bool = False
    exit_code: int | None = None
    command: list[str] = field(default_factory=list)
    command_str: str = ""
    slicer_version: str | None = None
    stdout: str = ""
    stderr: str = ""
    gcode_path: Path | None = None
    stats_json_path: Path | None = None
    result_json_path: Path | None = None
    log_path: Path | None = None
    config_snapshot_paths: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error_message: str | None = None
    duration_s: float = 0.0
    resource_metrics: ResourceMetrics = field(default_factory=ResourceMetrics)


class SlicerEngine(ABC):
    """Abstract interface implemented by every supported slicer backend."""

    engine_id: str = ""
    display_name: str = ""

    @abstractmethod
    def detect_executable(self) -> str | None:
        """Auto-detect an installed executable path or 'flatpak:<id>'."""

    @abstractmethod
    def inspect_version(self, executable: str) -> str | None:
        """Query the actual installed executable for its version string."""

    @abstractmethod
    def inspect_help(self, executable: str) -> str:
        """Return the executable's actual CLI help output."""

    @abstractmethod
    def prepare_command(
        self, request: SlicerRunRequest
    ) -> tuple[list[str], list[Path]]:
        """Build exact CLI argv and any config snapshot files created in output_dir."""

    @abstractmethod
    def collect_outputs(
        self, request: SlicerRunRequest, result: SlicerRunResult
    ) -> None:
        """Locate generated G-code, statistics JSON, warnings, etc. after exit."""

    def execute(self, request: SlicerRunRequest) -> SlicerRunResult:
        """Run the slicer subprocess with resource monitoring, timeout, and cancellation."""
        out_dir = Path(request.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / f"{self.engine_id}_run.log"

        result = SlicerRunResult(
            engine_id=self.engine_id,
            engine_name=self.display_name,
            success=False,
            log_path=log_path,
        )

        if not request.model_path.exists():
            result.error_message = f"Model file not found: {request.model_path}"
            return result

        if request.on_status:
            request.on_status(f"Inspecting {self.display_name} version...")
        result.slicer_version = self.inspect_version(request.executable)

        try:
            cmd, snapshots = self.prepare_command(request)
        except Exception as exc:
            result.error_message = f"Failed to prepare {self.display_name} command: {exc}"
            return result

        result.command = cmd
        result.command_str = shlex.join(cmd)
        result.config_snapshot_paths = snapshots

        if request.on_status:
            request.on_status(f"Running {self.display_name}...")

        start_mono = time.monotonic()
        stdout_chunks: list[str] = []
        stderr_chunks: list[str] = []

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=True,
            )
        except OSError as exc:
            result.error_message = f"Failed to start {self.display_name}: {exc}"
            result.duration_s = time.monotonic() - start_mono
            return result

        def _drain(stream: Any, bucket: list[str]) -> None:
            if stream is None:
                return
            try:
                for line in stream:
                    bucket.append(line)
            finally:
                try:
                    stream.close()
                except OSError:
                    pass

        t_out = threading.Thread(target=_drain, args=(proc.stdout, stdout_chunks), daemon=True)
        t_err = threading.Thread(target=_drain, args=(proc.stderr, stderr_chunks), daemon=True)
        t_out.start()
        t_err.start()

        monitor = ProcessTreeMonitor(
            proc.pid,
            interval_s=0.05,
            on_sample=request.on_resource_sample,
        )
        monitor.start()

        deadline = start_mono + request.timeout_s if request.timeout_s > 0 else None
        while proc.poll() is None:
            if request.cancel_event is not None and request.cancel_event.is_set():
                result.cancelled = True
                result.error_message = f"{self.display_name} slicing cancelled by user."
                kill_process_group(proc)
                break
            if deadline is not None and time.monotonic() >= deadline:
                result.timed_out = True
                result.error_message = (
                    f"{self.display_name} slicing timed out after {request.timeout_s:.0f}s."
                )
                kill_process_group(proc)
                break
            time.sleep(0.05)

        exit_code = proc.wait()
        t_out.join(timeout=2.0)
        t_err.join(timeout=2.0)
        metrics = monitor.stop(exit_code=exit_code)

        result.exit_code = exit_code
        result.duration_s = time.monotonic() - start_mono
        result.resource_metrics = metrics
        result.stdout = "".join(stdout_chunks)
        result.stderr = "".join(stderr_chunks)

        # Persist full command, stdout, stderr, and status for reproducibility.
        log_text = (
            f"Engine: {self.display_name}\n"
            f"Version: {result.slicer_version or 'unknown'}\n"
            f"Command: {result.command_str}\n"
            f"Exit code: {result.exit_code}\n"
            f"Duration: {result.duration_s:.3f} s\n"
            f"Cancelled: {result.cancelled}\n"
            f"Timed out: {result.timed_out}\n"
            f"Peak RAM: {metrics.peak_ram_mb:.2f} MB\n"
            f"Avg RAM: {metrics.avg_ram_mb:.2f} MB\n"
            f"Avg CPU: {metrics.cpu_percent_avg:.1f}%\n"
            f"\n--- STDOUT ---\n{result.stdout}"
            f"\n--- STDERR ---\n{result.stderr}\n"
        )
        log_path.write_text(log_text, encoding="utf-8")

        self.collect_outputs(request, result)

        if not result.cancelled and not result.timed_out:
            if exit_code == 0 and result.gcode_path is not None and result.gcode_path.exists():
                result.success = True
            elif exit_code != 0 and not result.error_message:
                result.error_message = (
                    f"{self.display_name} exited with code {exit_code}. "
                    f"See log: {log_path}"
                )
            elif result.gcode_path is None or not result.gcode_path.exists():
                result.error_message = (
                    result.error_message
                    or f"{self.display_name} completed without producing a G-code file."
                )

        return result
