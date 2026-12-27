"""Persistent application settings (JSON)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.engines import OrcaSlicerEngine, PrusaSlicerEngine

APP_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_SETTINGS_PATH = APP_ROOT / "benchmark_settings.json"


@dataclass
class EngineSettings:
    executable: str = ""
    printer_profile: str = ""
    filament_profile: str = ""
    process_profile: str = ""
    printer_preset_name: str = ""
    filament_preset_name: str = ""
    process_preset_name: str = ""
    datadir: str = ""


@dataclass
class AppSettings:
    results_dir: str = str(APP_ROOT / "results")
    db_path: str = str(APP_ROOT / "results" / "benchmark_history.sqlite")
    green_max_pct: float = 3.0
    yellow_max_pct: float = 7.0
    timeout_s: float = 300.0
    orca: EngineSettings = field(default_factory=EngineSettings)
    prusa: EngineSettings = field(default_factory=EngineSettings)

    def ensure_detected_executables(self) -> None:
        if not self.orca.executable:
            detected = OrcaSlicerEngine().detect_executable()
            if detected:
                self.orca.executable = detected
        if not self.prusa.executable:
            detected = PrusaSlicerEngine().detect_executable()
            if detected:
                self.prusa.executable = detected

    def save(self, path: Path = DEFAULT_SETTINGS_PATH) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = DEFAULT_SETTINGS_PATH) -> AppSettings:
        if not path.exists():
            cfg = cls()
            cfg.ensure_detected_executables()
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            cfg = cls(
                results_dir=raw.get("results_dir", str(APP_ROOT / "results")),
                db_path=raw.get(
                    "db_path", str(APP_ROOT / "results" / "benchmark_history.sqlite")
                ),
                green_max_pct=float(raw.get("green_max_pct", 3.0)),
                yellow_max_pct=float(raw.get("yellow_max_pct", 7.0)),
                timeout_s=float(raw.get("timeout_s", 300.0)),
                orca=EngineSettings(**(raw.get("orca") or {})),
                prusa=EngineSettings(**(raw.get("prusa") or {})),
            )
            cfg.ensure_detected_executables()
            return cfg
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            cfg = cls()
            cfg.ensure_detected_executables()
            return cfg
