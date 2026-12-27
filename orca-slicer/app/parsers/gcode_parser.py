"""Accurate G-code filament extrusion parser.

Supports:
- Absolute extrusion (M82) and relative extrusion (M83)
- G90/G91 interaction when not overridden by M82/M83 (standard RepRap/Marlin semantics)
- Extrusion resets (G92 E...)
- Retractions and unretractions (net extrusion cancellation rather than summing positive E)
- Motion commands G0, G1, G2, G3 (including arc extrusion moves)
- Multiple extruders / tool changes (T0, T1, ...)
- Per-tool filament diameter and density (with G-code comment fallback)
- Firmware retraction counters (G10/G11)

Formulae (from project spec):
    V (mm³)   = π × (d / 2)² × L
    Mass (g)  = V × ρ_mm3      where ρ_mm3 = ρ_g_cm3 / 1000.0
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

# Only these commands consume/reset extruder position.
_MOTION_COMMANDS = frozenset({"G0", "G1", "G2", "G3"})
_G92_COMMAND = "G92"

_LINE_NUMBER_RE = re.compile(r"^N\d+\s*")
_CHECKSUM_RE = re.compile(r"\*\d+\s*$")
_CMD_RE = re.compile(r"^([GMT]\d+)")
_E_PARAM_RE = re.compile(r"(?:^|\s)E([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)")
_COMMENT_KV_RE = re.compile(
    r"^;\s*(filament_diameter|filament_density)\s*[:=]\s*(.+?)\s*$", re.IGNORECASE
)
_TYPE_COMMENT_RE = re.compile(r"^;\s*TYPE\s*:\s*(.+?)\s*$", re.IGNORECASE)

DEFAULT_FILAMENT_DIAMETER_MM = 1.75
DEFAULT_FILAMENT_DENSITY_G_CM3 = 1.24


def calculate_filament_volume_mm3(length_mm: float, diameter_mm: float) -> float:
    """Return filament volume in mm³ using V = π × (d / 2)² × L."""
    if diameter_mm <= 0:
        raise ValueError(f"Filament diameter must be positive, got {diameter_mm}")
    radius_mm = diameter_mm / 2.0
    return math.pi * (radius_mm ** 2) * length_mm


def calculate_filament_mass_g(volume_mm3: float, density_g_cm3: float) -> float:
    """Return filament mass in grams using Mass = V × ρ (ρ converted g/cm³ -> g/mm³)."""
    if density_g_cm3 < 0:
        raise ValueError(f"Filament density cannot be negative, got {density_g_cm3}")
    density_g_mm3 = density_g_cm3 / 1000.0
    return volume_mm3 * density_g_mm3


def _parse_float_list(raw: str) -> list[float]:
    values: list[float] = []
    for part in re.split(r"[,;\s]+", raw.strip()):
        if not part:
            continue
        try:
            values.append(float(part))
        except ValueError:
            continue
    return values


@dataclass
class ExtruderUsage:
    """Tracked extrusion state and totals for a single tool/extruder."""

    tool_index: int
    current_e: float = 0.0
    net_length_mm: float = 0.0
    positive_length_mm: float = 0.0
    retracted_length_mm: float = 0.0
    custom_gcode_net_length_mm: float = 0.0
    last_e_delta: float = 0.0
    move_count: int = 0
    retraction_count: int = 0
    unretraction_count: int = 0
    g92_reset_count: int = 0
    diameter_mm: float = DEFAULT_FILAMENT_DIAMETER_MM
    density_g_cm3: float = DEFAULT_FILAMENT_DENSITY_G_CM3
    diameter_source: str = "default"
    density_source: str = "default"
    volume_mm3: float = 0.0
    mass_g: float = 0.0

    # Tracks retraction debt (positive when filament is currently retracted).
    _retracted_debt_mm: float = field(default=0.0, repr=False)
    peak_length_mm: float = 0.0
    unrecovered_retraction_mm: float = 0.0
    peak_volume_mm3: float = 0.0
    peak_mass_g: float = 0.0

    def finalize(self) -> None:
        self.unrecovered_retraction_mm = self._retracted_debt_mm
        self.volume_mm3 = calculate_filament_volume_mm3(
            self.net_length_mm, self.diameter_mm
        )
        self.mass_g = calculate_filament_mass_g(self.volume_mm3, self.density_g_cm3)
        self.peak_volume_mm3 = calculate_filament_volume_mm3(
            self.peak_length_mm, self.diameter_mm
        )
        self.peak_mass_g = calculate_filament_mass_g(
            self.peak_volume_mm3, self.density_g_cm3
        )


@dataclass
class GCodeExtrusionResult:
    """Aggregate filament extrusion result derived directly from G-code commands."""

    total_net_length_mm: float
    total_peak_length_mm: float
    total_unrecovered_retraction_mm: float
    total_positive_length_mm: float
    total_retracted_length_mm: float
    total_volume_mm3: float
    total_volume_cm3: float
    total_mass_g: float
    total_peak_volume_mm3: float
    total_peak_volume_cm3: float
    total_peak_mass_g: float
    per_tool: dict[int, ExtruderUsage]
    total_lines: int
    extrusion_moves: int
    g92_resets: int
    tool_changes: int
    firmware_retractions: int
    firmware_unretractions: int
    initial_extrusion_mode: str  # "absolute" or "relative"
    final_extrusion_mode: str
    saw_m82: bool
    saw_m83: bool
    saw_custom_type_markers: bool
    custom_gcode_net_length_mm: float
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_net_length_mm": round(self.total_net_length_mm, 6),
            "total_peak_length_mm": round(self.total_peak_length_mm, 6),
            "total_unrecovered_retraction_mm": round(
                self.total_unrecovered_retraction_mm, 6
            ),
            "total_positive_length_mm": round(self.total_positive_length_mm, 6),
            "total_retracted_length_mm": round(self.total_retracted_length_mm, 6),
            "total_volume_mm3": round(self.total_volume_mm3, 6),
            "total_volume_cm3": round(self.total_volume_cm3, 6),
            "total_mass_g": round(self.total_mass_g, 6),
            "total_peak_volume_mm3": round(self.total_peak_volume_mm3, 6),
            "total_peak_volume_cm3": round(self.total_peak_volume_cm3, 6),
            "total_peak_mass_g": round(self.total_peak_mass_g, 6),
            "total_lines": self.total_lines,
            "extrusion_moves": self.extrusion_moves,
            "g92_resets": self.g92_resets,
            "tool_changes": self.tool_changes,
            "firmware_retractions": self.firmware_retractions,
            "firmware_unretractions": self.firmware_unretractions,
            "initial_extrusion_mode": self.initial_extrusion_mode,
            "final_extrusion_mode": self.final_extrusion_mode,
            "saw_m82": self.saw_m82,
            "saw_m83": self.saw_m83,
            "saw_custom_type_markers": self.saw_custom_type_markers,
            "custom_gcode_net_length_mm": round(self.custom_gcode_net_length_mm, 6),
            "warnings": list(self.warnings),
            "per_tool": {
                str(idx): {
                    "tool_index": u.tool_index,
                    "net_length_mm": round(u.net_length_mm, 6),
                    "peak_length_mm": round(u.peak_length_mm, 6),
                    "unrecovered_retraction_mm": round(u.unrecovered_retraction_mm, 6),
                    "positive_length_mm": round(u.positive_length_mm, 6),
                    "retracted_length_mm": round(u.retracted_length_mm, 6),
                    "custom_gcode_net_length_mm": round(u.custom_gcode_net_length_mm, 6),
                    "move_count": u.move_count,
                    "retraction_count": u.retraction_count,
                    "unretraction_count": u.unretraction_count,
                    "g92_reset_count": u.g92_reset_count,
                    "diameter_mm": u.diameter_mm,
                    "density_g_cm3": u.density_g_cm3,
                    "diameter_source": u.diameter_source,
                    "density_source": u.density_source,
                    "volume_mm3": round(u.volume_mm3, 6),
                    "mass_g": round(u.mass_g, 6),
                    "peak_volume_mm3": round(u.peak_volume_mm3, 6),
                    "peak_mass_g": round(u.peak_mass_g, 6),
                }
                for idx, u in sorted(self.per_tool.items())
            },
        }


def parse_gcode_lines(
    lines: Iterable[str],
    *,
    filament_diameters_mm: Sequence[float] | None = None,
    filament_densities_g_cm3: Sequence[float] | None = None,
    default_relative_extrusion: bool = False,
) -> GCodeExtrusionResult:
    """Parse G-code lines and calculate net filament usage per tool and in total.

    Args:
        lines: Iterable of raw G-code lines.
        filament_diameters_mm: Optional override diameters per tool index (mm).
            If a single value is supplied, it applies to all tools.
        filament_densities_g_cm3: Optional override densities per tool index (g/cm³).
            If a single value is supplied, it applies to all tools.
        default_relative_extrusion: Initial E mode before any M82/M83 command.
    """
    relative_e = default_relative_extrusion
    explicit_e_mode = False
    initial_mode = "relative" if relative_e else "absolute"

    current_tool = 0
    tools: dict[int, ExtruderUsage] = {}
    meta_diameters: list[float] = []
    meta_densities: list[float] = []

    saw_m82 = False
    saw_m83 = False
    saw_custom_type_markers = False
    in_custom_block = False

    total_lines = 0
    extrusion_moves = 0
    g92_resets = 0
    tool_changes = 0
    firmware_retractions = 0
    firmware_unretractions = 0
    warnings: list[str] = []

    def get_tool(idx: int) -> ExtruderUsage:
        if idx not in tools:
            tools[idx] = ExtruderUsage(tool_index=idx)
        return tools[idx]

    for raw_line in lines:
        total_lines += 1
        stripped = raw_line.strip()
        if not stripped:
            continue

        # Capture comment metadata / feature type markers.
        comment_idx = stripped.find(";")
        if comment_idx != -1:
            comment = stripped[comment_idx:]
            kv_match = _COMMENT_KV_RE.match(comment)
            if kv_match:
                key = kv_match.group(1).lower()
                vals = _parse_float_list(kv_match.group(2))
                if vals:
                    if key == "filament_diameter" and not meta_diameters:
                        meta_diameters = vals
                    elif key == "filament_density" and not meta_densities:
                        meta_densities = [v for v in vals if v >= 0]
            type_match = _TYPE_COMMENT_RE.match(comment)
            if type_match:
                saw_custom_type_markers = True
                in_custom_block = type_match.group(1).strip().lower() == "custom"
            code = stripped[:comment_idx].strip()
        else:
            code = stripped

        if not code:
            continue

        # Strip optional N<line> prefix and *<checksum> suffix.
        if code.startswith("N"):
            code = _LINE_NUMBER_RE.sub("", code)
        if "*" in code:
            code = _CHECKSUM_RE.sub("", code).strip()
        if not code:
            continue

        cmd_match = _CMD_RE.match(code.upper())
        if not cmd_match:
            continue
        cmd = cmd_match.group(1)

        if cmd == "M82":
            relative_e = False
            explicit_e_mode = True
            saw_m82 = True
            continue
        if cmd == "M83":
            relative_e = True
            explicit_e_mode = True
            saw_m83 = True
            continue
        if cmd == "G90":
            # In RepRap/Marlin semantics, G90 sets E to absolute only if M82/M83
            # has not explicitly selected E addressing (or conservative tracking).
            if not explicit_e_mode:
                relative_e = False
            continue
        if cmd == "G91":
            if not explicit_e_mode:
                relative_e = True
            continue
        if cmd == "G10":
            firmware_retractions += 1
            continue
        if cmd == "G11":
            firmware_unretractions += 1
            continue

        if cmd.startswith("T"):
            try:
                new_tool = int(cmd[1:])
            except ValueError:
                continue
            if new_tool != current_tool:
                tool_changes += 1
                current_tool = new_tool
            # Ensure tool exists so multi-tool counts stay complete if it extrudes later.
            continue

        if cmd == _G92_COMMAND:
            e_match = _E_PARAM_RE.search(code)
            if e_match:
                new_e = float(e_match.group(1))
                usage = get_tool(current_tool)
                usage.current_e = new_e
                usage.g92_reset_count += 1
                g92_resets += 1
            continue

        if cmd in _MOTION_COMMANDS:
            e_match = _E_PARAM_RE.search(code)
            if not e_match:
                continue
            e_val = float(e_match.group(1))
            usage = get_tool(current_tool)

            if relative_e:
                delta = e_val
                usage.current_e += delta
            else:
                delta = e_val - usage.current_e
                usage.current_e = e_val

            if delta == 0.0:
                continue

            extrusion_moves += 1
            usage.move_count += 1
            usage.net_length_mm += delta
            if usage.net_length_mm > usage.peak_length_mm:
                usage.peak_length_mm = usage.net_length_mm
            if in_custom_block:
                usage.custom_gcode_net_length_mm += delta
            usage.last_e_delta = delta

            if delta > 0:
                usage.positive_length_mm += delta
                if usage._retracted_debt_mm > 0:
                    usage.unretraction_count += 1
                    usage._retracted_debt_mm = max(0.0, usage._retracted_debt_mm - delta)
            else:
                usage.retracted_length_mm += abs(delta)
                usage.retraction_count += 1
                usage._retracted_debt_mm += abs(delta)

    # Resolve filament diameter & density per tool.
    def resolve_param(
        tool_idx: int,
        overrides: Sequence[float] | None,
        metadata: list[float],
        default_val: float,
    ) -> tuple[float, str]:
        if overrides:
            if tool_idx < len(overrides):
                return float(overrides[tool_idx]), "override"
            if len(overrides) == 1:
                return float(overrides[0]), "override"
        if metadata:
            if tool_idx < len(metadata):
                return float(metadata[tool_idx]), "gcode_metadata"
            if len(metadata) == 1:
                return float(metadata[0]), "gcode_metadata"
        return default_val, "default"

    # Also ignore non-positive metadata values (e.g. density = 0) with a warning.
    valid_meta_densities = [d for d in meta_densities if d > 0]
    if meta_densities and len(valid_meta_densities) < len(meta_densities):
        warnings.append(
            "G-code metadata contained zero filament_density; fell back to default/override."
        )

    valid_meta_diameters = [d for d in meta_diameters if d > 0]
    if meta_diameters and len(valid_meta_diameters) < len(meta_diameters):
        warnings.append(
            "G-code metadata contained non-positive filament_diameter; fell back to default/override."
        )

    total_net = 0.0
    total_peak = 0.0
    total_unrecovered = 0.0
    total_pos = 0.0
    total_ret = 0.0
    total_vol = 0.0
    total_mass = 0.0
    total_peak_vol = 0.0
    total_peak_mass = 0.0
    total_custom = 0.0

    for idx in sorted(tools):
        u = tools[idx]
        d_val, d_src = resolve_param(
            idx, filament_diameters_mm, valid_meta_diameters, DEFAULT_FILAMENT_DIAMETER_MM
        )
        rho_val, rho_src = resolve_param(
            idx,
            filament_densities_g_cm3,
            valid_meta_densities,
            DEFAULT_FILAMENT_DENSITY_G_CM3,
        )
        u.diameter_mm = d_val
        u.diameter_source = d_src
        u.density_g_cm3 = rho_val
        u.density_source = rho_src
        u.finalize()

        if u.net_length_mm < 0:
            warnings.append(
                f"Tool T{idx} has negative net extrusion ({u.net_length_mm:.3f} mm). "
                "Check initial extrusion mode (M82/M83) or start/end G-code."
            )
        if u._retracted_debt_mm > 0.5:
            warnings.append(
                f"Tool T{idx} ended with {u._retracted_debt_mm:.2f} mm unrecovered retraction "
                "(common if end G-code retracts without unretracting)."
            )

        total_net += u.net_length_mm
        total_peak += u.peak_length_mm
        total_unrecovered += u.unrecovered_retraction_mm
        total_pos += u.positive_length_mm
        total_ret += u.retracted_length_mm
        total_vol += u.volume_mm3
        total_mass += u.mass_g
        total_peak_vol += u.peak_volume_mm3
        total_peak_mass += u.peak_mass_g
        total_custom += u.custom_gcode_net_length_mm

    if not saw_m82 and not saw_m83:
        warnings.append(
            f"No M82/M83 found in G-code; assumed {initial_mode} extrusion mode."
        )

    if firmware_retractions or firmware_unretractions:
        warnings.append(
            f"Detected firmware retraction commands (G10={firmware_retractions}, "
            f"G11={firmware_unretractions}). Length cannot be computed without firmware config."
        )

    return GCodeExtrusionResult(
        total_net_length_mm=total_net,
        total_peak_length_mm=total_peak,
        total_unrecovered_retraction_mm=total_unrecovered,
        total_positive_length_mm=total_pos,
        total_retracted_length_mm=total_ret,
        total_volume_mm3=total_vol,
        total_volume_cm3=total_vol / 1000.0,
        total_mass_g=total_mass,
        total_peak_volume_mm3=total_peak_vol,
        total_peak_volume_cm3=total_peak_vol / 1000.0,
        total_peak_mass_g=total_peak_mass,
        per_tool=tools,
        total_lines=total_lines,
        extrusion_moves=extrusion_moves,
        g92_resets=g92_resets,
        tool_changes=tool_changes,
        firmware_retractions=firmware_retractions,
        firmware_unretractions=firmware_unretractions,
        initial_extrusion_mode=initial_mode,
        final_extrusion_mode="relative" if relative_e else "absolute",
        saw_m82=saw_m82,
        saw_m83=saw_m83,
        saw_custom_type_markers=saw_custom_type_markers,
        custom_gcode_net_length_mm=total_custom,
        warnings=warnings,
    )


def parse_gcode_file(
    gcode_path: str | Path,
    *,
    filament_diameters_mm: Sequence[float] | None = None,
    filament_densities_g_cm3: Sequence[float] | None = None,
    default_relative_extrusion: bool = False,
) -> GCodeExtrusionResult:
    """Parse a G-code file from disk and return extrusion totals."""
    path = Path(gcode_path)
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return parse_gcode_lines(
            f,
            filament_diameters_mm=filament_diameters_mm,
            filament_densities_g_cm3=filament_densities_g_cm3,
            default_relative_extrusion=default_relative_extrusion,
        )
