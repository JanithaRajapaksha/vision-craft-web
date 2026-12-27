"""Modular slicing engine integrations."""

from app.engines.base import (
    SlicerEngine,
    SlicerRunRequest,
    SlicerRunResult,
    build_base_command,
    kill_process_group,
)
from app.engines.orca import OrcaSlicerEngine
from app.engines.prusa import PrusaSlicerEngine

ENGINE_REGISTRY: dict[str, type[SlicerEngine]] = {
    "orcaslicer": OrcaSlicerEngine,
    "prusaslicer": PrusaSlicerEngine,
}

__all__ = [
    "ENGINE_REGISTRY",
    "OrcaSlicerEngine",
    "PrusaSlicerEngine",
    "SlicerEngine",
    "SlicerRunRequest",
    "SlicerRunResult",
    "build_base_command",
    "kill_process_group",
]
