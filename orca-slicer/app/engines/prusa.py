"""PrusaSlicer CLI engine integration.

Verified CLI flags against installed PrusaSlicer-2.9.8+flathub.org
(com.prusa3d.PrusaSlicer).

IMPORTANT Flatpak note:
    The Flatpak default entrypoint script backgrounds /app/bin/prusa-slicer with '&',
    which breaks exit codes, stdout/stderr capture, and psutil monitoring.
    We therefore invoke: flatpak run --command=prusa-slicer com.prusa3d.PrusaSlicer
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.engines.base import (
    FLATPAK_PREFIX,
    SlicerEngine,
    SlicerRunRequest,
    SlicerRunResult,
    build_base_command,
)

_PRUSA_VERSION_RE = re.compile(r"PrusaSlicer[- ]v?([0-9][^\s]*)", re.IGNORECASE)
_FLATPAK_ID = "com.prusa3d.PrusaSlicer"

# Mapping from common Orca/neutral custom keys -> verified PrusaSlicer FFF CLI flags.
_COMMON_KEY_TO_FLAG: dict[str, str] = {
    "layer_height": "--layer-height",
    "initial_layer_print_height": "--first-layer-height",
    "first_layer_height": "--first-layer-height",
    "wall_loops": "--perimeters",
    "perimeters": "--perimeters",
    "sparse_infill_density": "--fill-density",
    "fill_density": "--fill-density",
    "sparse_infill_pattern": "--fill-pattern",
    "fill_pattern": "--fill-pattern",
    "filament_diameter": "--filament-diameter",
    "filament_density": "--filament-density",
    "filament_type": "--filament-type",
    "nozzle_diameter": "--nozzle-diameter",
    "enable_support": "--support-material",
    "support_material": "--support-material",
    "top_shell_layers": "--top-solid-layers",
    "bottom_shell_layers": "--bottom-solid-layers",
    "nozzle_temperature": "--temperature",
    "hot_plate_temp": "--bed-temperature",
    "bed_shape": "--bed-shape",
}


class PrusaSlicerEngine(SlicerEngine):
    """PrusaSlicer CLI slicing adapter (optional comparison engine)."""

    engine_id = "prusaslicer"
    display_name = "PrusaSlicer"

    def detect_executable(self) -> str | None:
        for candidate in ("prusa-slicer", "prusaslicer", "PrusaSlicer"):
            found = shutil.which(candidate)
            if found:
                return found
        if shutil.which("flatpak"):
            try:
                proc = subprocess.run(
                    ["flatpak", "info", _FLATPAK_ID],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode == 0:
                    return f"{FLATPAK_PREFIX}{_FLATPAK_ID}"
            except (OSError, subprocess.SubprocessError):
                pass
        return None

    def inspect_help(self, executable: str) -> str:
        cmd = build_base_command(executable, flatpak_command="prusa-slicer") + ["--help"]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20
        )
        return (proc.stdout or "") + (proc.stderr or "")

    def inspect_version(self, executable: str) -> str | None:
        try:
            text = self.inspect_help(executable)
        except (OSError, subprocess.SubprocessError):
            return None
        match = _PRUSA_VERSION_RE.search(text)
        return match.group(1) if match else None

    def prepare_command(
        self, request: SlicerRunRequest
    ) -> tuple[list[str], list[Path]]:
        out_dir = Path(request.output_dir)
        cfg_dir = out_dir / "configs"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        snapshots: list[Path] = []

        gcode_out = out_dir / f"{request.model_path.stem}.gcode"
        cmd = build_base_command(request.executable, flatpak_command="prusa-slicer")

        if request.datadir:
            cmd.extend(["--datadir", str(request.datadir)])

        # Load INI profiles (never modify originals; snapshot copies for reproducibility).
        for label, profile_path in (
            ("printer", request.printer_profile),
            ("process", request.process_profile),
            ("filament", request.filament_profile),
        ):
            if profile_path and profile_path.exists():
                snap = cfg_dir / f"prusa_{label}_{profile_path.name}"
                snap.write_bytes(profile_path.read_bytes())
                snapshots.append(snap)
                cmd.extend(["--load", str(snap)])

        if request.printer_preset_name:
            cmd.extend(["--printer-profile", request.printer_preset_name])
        if request.process_preset_name:
            cmd.extend(["--print-profile", request.process_preset_name])
        if request.filament_preset_name:
            cmd.extend(["--material-profile", request.filament_preset_name])

        # Record custom settings snapshot.
        effective_custom: dict[str, Any] = dict(request.custom_settings)
        if not request.printer_profile and not request.printer_preset_name:
            effective_custom.setdefault("bed_shape", "0x0,220x0,220x220,0x220")
            effective_custom.setdefault("nozzle_diameter", "0.4")
        if not request.filament_profile and not request.filament_preset_name:
            effective_custom.setdefault("filament_diameter", "1.75")
            effective_custom.setdefault("filament_density", "1.24")
        if not request.process_profile and not request.process_preset_name:
            effective_custom.setdefault("layer_height", "0.2")
            effective_custom.setdefault("perimeters", "2")
            effective_custom.setdefault("fill_density", "20%")

        snap_json = cfg_dir / "prusa_custom_overrides.json"
        snap_json.write_text(json.dumps(effective_custom, indent=2), encoding="utf-8")
        snapshots.append(snap_json)

        used_flags: set[str] = set()
        for key, raw_val in effective_custom.items():
            if raw_val is None or raw_val == "":
                continue
            flag = _COMMON_KEY_TO_FLAG.get(key)
            if not flag or flag in used_flags:
                continue
            val = raw_val[0] if isinstance(raw_val, list) and raw_val else raw_val
            if flag == "--support-material":
                if str(val).lower() in ("1", "true", "yes"):
                    cmd.append("--support-material")
                    used_flags.add(flag)
                continue
            cmd.extend([flag, str(val)])
            used_flags.add(flag)

        cmd.extend(
            [
                "--export-gcode",
                "--ensure-on-bed",
                "--center",
                "110,110",
                "--output",
                str(gcode_out),
                str(request.model_path),
            ]
        )
        return cmd, snapshots

    def collect_outputs(
        self, request: SlicerRunRequest, result: SlicerRunResult
    ) -> None:
        out_dir = Path(request.output_dir)
        expected = out_dir / f"{request.model_path.stem}.gcode"
        if expected.exists():
            result.gcode_path = expected
        else:
            gcodes = sorted(out_dir.glob("*.gcode"))
            if gcodes:
                result.gcode_path = gcodes[0]

        # Capture PrusaSlicer stability/support warnings from stdout/stderr.
        combined = (result.stdout or "") + "\n" + (result.stderr or "")
        for line in combined.splitlines():
            low = line.lower()
            if "print warning:" in low or "floating bridge" in low or "consider enabling" in low:
                clean = line.strip()
                if clean and clean not in result.warnings:
                    result.warnings.append(clean)
