"""OrcaSlicer CLI engine integration.

Verified CLI flags against installed OrcaSlicer-2.5.5 (com.orcaslicer.OrcaSlicer):
    --load-settings "machine.json;process.json"
    --load-filaments "filament.json;..."
    --datadir dir
    --arrange 1|0
    --orient 1|0
    --ensure-on-bed
    --slice 0
    --export-statistics   (writes plate_N.statistics.json alongside plate_N.gcode)
    --export-settings settings.json|-
    --outputdir dir
    --logfile file
    --help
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
from app.parsers.metadata_parser import extract_result_json_warnings

_ORCA_VERSION_RE = re.compile(r"OrcaSlicer[- ]v?([0-9][^\s:]*)", re.IGNORECASE)
_FLATPAK_ID = "com.orcaslicer.OrcaSlicer"


def _normalize_orca_custom_value(key: str, value: Any) -> Any:
    """Ensure list-typed OrcaSlicer filament/machine keys stay string lists."""
    list_keys = {
        "nozzle_diameter",
        "filament_type",
        "filament_diameter",
        "filament_density",
        "nozzle_temperature",
        "nozzle_temperature_initial_layer",
        "hot_plate_temp",
        "hot_plate_temp_initial_layer",
        "cool_plate_temp",
        "cool_plate_temp_initial_layer",
        "printable_area",
    }
    if key in list_keys:
        if isinstance(value, list):
            return [str(v) for v in value]
        return [str(value)]
    return str(value) if not isinstance(value, (list, dict)) else value


class OrcaSlicerEngine(SlicerEngine):
    """OrcaSlicer CLI slicing adapter."""

    engine_id = "orcaslicer"
    display_name = "OrcaSlicer"

    def detect_executable(self) -> str | None:
        # Never match /usr/bin/orca (GNOME screen reader).
        for candidate in ("orca-slicer", "orcaslicer", "OrcaSlicer"):
            found = shutil.which(candidate)
            if found:
                return found
        # Check Flatpak installation.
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
        cmd = build_base_command(executable) + ["--help"]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20
        )
        return (proc.stdout or "") + (proc.stderr or "")

    def inspect_version(self, executable: str) -> str | None:
        try:
            text = self.inspect_help(executable)
        except (OSError, subprocess.SubprocessError):
            return None
        match = _ORCA_VERSION_RE.search(text)
        return match.group(1) if match else None

    def _clone_or_build_profiles(
        self, request: SlicerRunRequest, out_dir: Path
    ) -> tuple[list[Path], list[Path], list[Path]]:
        """Copy user profiles (never modifying originals) and apply custom overrides."""
        settings_dir = out_dir / "configs"
        settings_dir.mkdir(parents=True, exist_ok=True)
        snapshots: list[Path] = []

        def _load_json(path: Path) -> dict[str, Any]:
            return json.loads(path.read_text(encoding="utf-8"))

        machine_data: dict[str, Any] | None = None
        process_data: dict[str, Any] | None = None
        filament_data: dict[str, Any] | None = None

        if request.printer_profile and request.printer_profile.exists():
            machine_data = _load_json(request.printer_profile)
        if request.process_profile and request.process_profile.exists():
            process_data = _load_json(request.process_profile)
        if request.filament_profile and request.filament_profile.exists():
            filament_data = _load_json(request.filament_profile)

        # Fallback minimal valid profiles when none are provided (never mutates defaults).
        if machine_data is None:
            machine_data = {
                "type": "machine",
                "name": "Benchmark Default Machine",
                "from": "User",
                "instantiation": "true",
                "printer_settings_id": "Benchmark Default Machine",
                "printable_area": ["0x0", "220x0", "220x220", "0x220"],
                "printable_height": "250",
                "nozzle_diameter": ["0.4"],
                "gcode_flavor": "marlin",
                "use_relative_e_distances": "0",
                "machine_start_gcode": "G28\nG1 Z5 F5000\n",
                "machine_end_gcode": "M104 S0\nM140 S0\nG28 X0\nM84\n",
            }
        if process_data is None:
            process_data = {
                "type": "process",
                "name": "Benchmark Default Process",
                "from": "User",
                "instantiation": "true",
                "print_settings_id": "Benchmark Default Process",
                "layer_height": "0.2",
                "initial_layer_print_height": "0.2",
                "wall_loops": "2",
                "sparse_infill_density": "20%",
                "enable_support": "0",
            }
        if filament_data is None:
            filament_data = {
                "type": "filament",
                "name": "Benchmark Default PLA",
                "from": "User",
                "instantiation": "true",
                "filament_settings_id": ["Benchmark Default PLA"],
                "filament_type": ["PLA"],
                "filament_diameter": ["1.75"],
                "filament_density": ["1.24"],
                "nozzle_temperature": ["200"],
                "nozzle_temperature_initial_layer": ["200"],
                "hot_plate_temp": ["60"],
                "hot_plate_temp_initial_layer": ["60"],
            }

        # Apply custom overrides to the appropriate profile bucket cleanly.
        machine_keys = {
            "printable_area",
            "printable_height",
            "nozzle_diameter",
            "gcode_flavor",
            "use_relative_e_distances",
            "layer_change_gcode",
            "machine_start_gcode",
            "machine_end_gcode",
        }
        filament_keys = {
            "filament_type",
            "filament_diameter",
            "filament_density",
            "nozzle_temperature",
            "nozzle_temperature_initial_layer",
            "hot_plate_temp",
            "hot_plate_temp_initial_layer",
            "cool_plate_temp",
            "cool_plate_temp_initial_layer",
            "filament_flow_ratio",
        }
        for key, raw_val in request.custom_settings.items():
            if raw_val is None or raw_val == "" or key == "auto_orient":
                continue
            val = _normalize_orca_custom_value(key, raw_val)
            if key in machine_keys:
                machine_data[key] = val
            elif key in filament_keys:
                filament_data[key] = val
            else:
                process_data[key] = val

        machine_path = settings_dir / "orca_machine.json"
        process_path = settings_dir / "orca_process.json"
        filament_path = settings_dir / "orca_filament.json"
        machine_path.write_text(json.dumps(machine_data, indent=2), encoding="utf-8")
        process_path.write_text(json.dumps(process_data, indent=2), encoding="utf-8")
        filament_path.write_text(json.dumps(filament_data, indent=2), encoding="utf-8")
        snapshots.extend([machine_path, process_path, filament_path])

        return [machine_path, process_path], [filament_path], snapshots

    def prepare_command(
        self, request: SlicerRunRequest
    ) -> tuple[list[str], list[Path]]:
        out_dir = Path(request.output_dir)
        setting_paths, filament_paths, snapshots = self._clone_or_build_profiles(
            request, out_dir
        )

        cmd = build_base_command(request.executable)
        if request.datadir:
            cmd.extend(["--datadir", str(request.datadir)])
        cmd.extend(["--load-settings", ";".join(str(p) for p in setting_paths)])
        cmd.extend(["--load-filaments", ";".join(str(p) for p in filament_paths)])
        orient_flag = str(request.custom_settings.get("auto_orient", "1"))
        if orient_flag not in ("0", "1"):
            orient_flag = "1"
        cmd.extend(
            [
                "--arrange",
                "1",
                "--orient",
                orient_flag,
                "--ensure-on-bed",
                "--slice",
                "0",
                "--export-statistics",
                "--outputdir",
                str(out_dir),
                str(request.model_path),
            ]
        )
        return cmd, snapshots

    def collect_outputs(
        self, request: SlicerRunRequest, result: SlicerRunResult
    ) -> None:
        out_dir = Path(request.output_dir)
        gcodes = sorted(out_dir.glob("plate_*.gcode"))
        if not gcodes:
            gcodes = sorted(out_dir.glob("*.gcode"))
        if gcodes:
            result.gcode_path = gcodes[0]

        stats = sorted(out_dir.glob("plate_*.statistics.json"))
        if stats:
            result.stats_json_path = stats[0]

        result_json = out_dir / "result.json"
        if result_json.exists():
            result.result_json_path = result_json
            result.warnings.extend(extract_result_json_warnings(result_json))
            try:
                data = json.loads(result_json.read_text(encoding="utf-8"))
                err = data.get("error_string")
                if data.get("return_code", 0) != 0 and err:
                    result.error_message = err
            except (OSError, json.JSONDecodeError):
                pass
