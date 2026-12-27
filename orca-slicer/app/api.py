"""Minimalist FastAPI service for OrcaSlicer filament weight (g) & print-time estimation.

Run:
    .venv/bin/uvicorn app.api:app --host 0.0.0.0 --port 8090

Endpoints:
    GET  /          Minimal web UI (upload STL/3MF -> view grams & print time)
    GET  /health    Slicer availability & version
    POST /estimate  Multipart STL/3MF upload -> JSON weight & estimated print time
"""

from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from app.engines.base import SlicerRunRequest
from app.engines.orca import OrcaSlicerEngine
from app.parsers.gcode_parser import parse_gcode_file
from app.parsers.metadata_parser import (
    merge_orca_statistics_json,
    parse_gcode_metadata_file,
)
from app.utils.files import format_duration
from app.utils.settings import AppSettings

_ALLOWED_EXTENSIONS = {".stl", ".3mf"}
_SLICE_LOCK = threading.Lock()

app = FastAPI(
    title="OrcaSlicer Estimate API",
    version="0.1.0",
    description="Minimalist standalone API returning filament weight (g) and estimated print time.",
)

_SIMPLE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OrcaSlicer Estimator</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background:#f3f4f6; color:#111827; margin:0; padding:32px 16px; }
  .wrap { max-width:560px; margin:0 auto; }
  h1 { font-size:24px; margin:0 0 4px; }
  .sub { color:#6b7280; font-size:13px; margin:0 0 20px; }
  .panel { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:20px; margin-bottom:16px; }
  .row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-top:12px; font-size:13px; }
  input[type=text], input[type=number] { width:72px; padding:6px 8px; border:1px solid #d1d5db; border-radius:6px; }
  button { background:#2563eb; color:#fff; border:none; border-radius:8px; padding:10px 20px; font-size:14px; font-weight:600; cursor:pointer; }
  button:disabled { background:#93c5fd; cursor:wait; }
  .cards { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
  .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:20px 12px; text-align:center; }
  .card .lbl { font-size:11px; font-weight:600; color:#6b7280; letter-spacing:.04em; }
  .card .val { font-size:34px; font-weight:700; color:#1d4ed8; margin:6px 0 2px; }
  .card .meta { font-size:12px; color:#9ca3af; }
  .status { font-size:12px; color:#6b7280; margin-top:12px; }
  .err { color:#dc2626; }
</style>
</head>
<body>
<div class="wrap">
  <h1>OrcaSlicer Estimator</h1>
  <p class="sub">Ender-3 V3 Plus &bull; eSUN PLA+</p>
  <form id="f" class="panel">
    <input id="file" type="file" accept=".stl,.3mf,.STL,.3MF" required>
    <div class="row">
      <label>Infill <input id="infill" type="text" value="10%"></label>
      <label>Layer <input id="layer" type="number" step="0.04" value="0.2"></label>
      <label>Walls <input id="walls" type="number" min="1" value="2"></label>
      <label><input id="supports" type="checkbox"> Supports</label>
      <label><input id="orient" type="checkbox" checked> Auto-Orient</label>
    </div>
    <div class="row"><button id="btn" type="submit">Estimate</button></div>
    <div id="status" class="status"></div>
  </form>
  <div class="cards">
    <div class="card"><div class="lbl">WEIGHT</div><div id="w" class="val">—</div><div id="wm" class="meta"></div></div>
    <div class="card"><div class="lbl">PRINT TIME</div><div id="t" class="val">—</div><div id="tm" class="meta"></div></div>
  </div>
</div>
<script>
const f = document.getElementById('f'), btn = document.getElementById('btn'), st = document.getElementById('status');
f.addEventListener('submit', async (e) => {
  e.preventDefault();
  const file = document.getElementById('file').files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file);
  fd.append('infill', document.getElementById('infill').value);
  fd.append('layer_height', document.getElementById('layer').value);
  fd.append('walls', document.getElementById('walls').value);
  fd.append('supports', document.getElementById('supports').checked);
  fd.append('auto_orient', document.getElementById('orient').checked);
  btn.disabled = true; st.className = 'status'; st.textContent = 'Slicing with OrcaSlicer...';
  try {
    const r = await fetch('/estimate', { method: 'POST', body: fd });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'Slicing failed');
    document.getElementById('w').textContent = d.weight_g.toFixed(2) + ' g';
    document.getElementById('wm').textContent = d.support_weight_g > 0
      ? `model ${d.model_weight_g.toFixed(2)} g + support ${d.support_weight_g.toFixed(2)} g`
      : `${(d.filament_length_mm / 1000).toFixed(2)} m filament`;
    document.getElementById('t').textContent = d.print_time;
    document.getElementById('tm').textContent = `${Math.round(d.print_time_s / 60)} min total`;
    st.textContent = `${d.model_filename} • sliced in ${d.slice_duration_s.toFixed(2)} s • peak RAM ${d.peak_ram_mb.toFixed(0)} MB`;
  } catch (err) {
    st.className = 'status err'; st.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});
</script>
</body>
</html>
"""


def _run_estimate_sync(
    model_path: Path,
    original_name: str,
    *,
    infill: str,
    layer_height: float,
    walls: int,
    supports: bool,
    auto_orient: bool,
    filament_density: float,
    filament_diameter: float,
) -> dict:
    settings = AppSettings.load()
    if not settings.orca.executable:
        raise RuntimeError("OrcaSlicer executable not found.")

    # Keep temp dirs under home (results/.api_tmp) so Flatpak OrcaSlicer can access them.
    scratch_root = Path(settings.results_dir) / ".api_tmp"
    scratch_root.mkdir(parents=True, exist_ok=True)
    engine = OrcaSlicerEngine()
    with tempfile.TemporaryDirectory(prefix="orca_est_", dir=scratch_root) as tmp:
        out_dir = Path(tmp) / "out"
        req = SlicerRunRequest(
            model_path=model_path,
            output_dir=out_dir,
            executable=settings.orca.executable,
            printer_profile=Path(settings.orca.printer_profile)
            if settings.orca.printer_profile
            else None,
            filament_profile=Path(settings.orca.filament_profile)
            if settings.orca.filament_profile
            else None,
            process_profile=Path(settings.orca.process_profile)
            if settings.orca.process_profile
            else None,
            custom_settings={
                "sparse_infill_density": infill if "%" in infill else f"{infill}%",
                "layer_height": str(layer_height),
                "wall_loops": str(walls),
                "enable_support": "1" if supports else "0",
                "auto_orient": "1" if auto_orient else "0",
                "filament_density": str(filament_density),
                "filament_diameter": str(filament_diameter),
            },
            timeout_s=settings.timeout_s,
        )

        # Serialize slicing so low-memory VMs run only one slicer process at a time.
        with _SLICE_LOCK:
            res = engine.execute(req)

        if not res.success or res.gcode_path is None:
            raise RuntimeError(res.error_message or "OrcaSlicer failed to slice model.")

        meta = parse_gcode_metadata_file(res.gcode_path)
        if res.stats_json_path and res.stats_json_path.exists():
            meta = merge_orca_statistics_json(meta, res.stats_json_path)

        gcode_res = parse_gcode_file(
            res.gcode_path,
            filament_diameters_mm=[filament_diameter],
            filament_densities_g_cm3=[filament_density],
        )

        weight_g = (
            meta.filament_weight_g
            if meta.filament_weight_g is not None
            else gcode_res.total_peak_mass_g
        )
        length_mm = (
            meta.filament_length_mm
            if meta.filament_length_mm is not None
            else gcode_res.total_peak_length_mm
        )
        time_s = meta.estimated_time_s

        return {
            "model_filename": original_name,
            "weight_g": round(float(weight_g), 2),
            "model_weight_g": round(float(meta.model_weight_g if meta.model_weight_g is not None else weight_g), 2),
            "support_weight_g": round(float(meta.support_weight_g or 0.0), 2),
            "filament_length_mm": round(float(length_mm), 2),
            "print_time_s": round(float(time_s), 1) if time_s is not None else None,
            "print_time": format_duration(time_s),
            "slice_duration_s": round(res.resource_metrics.duration_s, 3),
            "peak_ram_mb": round(res.resource_metrics.peak_ram_mb, 1),
            "slicer": f"OrcaSlicer {res.slicer_version or 'unknown'}",
        }


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _SIMPLE_HTML


@app.get("/health")
def health() -> dict:
    settings = AppSettings.load()
    exe = settings.orca.executable
    ver = OrcaSlicerEngine().inspect_version(exe) if exe else None
    return {
        "status": "ok" if exe else "missing_slicer",
        "executable": exe or None,
        "slicer_version": ver,
        "profiles": {
            "printer": Path(settings.orca.printer_profile).name if settings.orca.printer_profile else None,
            "process": Path(settings.orca.process_profile).name if settings.orca.process_profile else None,
            "filament": Path(settings.orca.filament_profile).name if settings.orca.filament_profile else None,
        },
    }


@app.post("/estimate")
async def estimate(
    file: UploadFile = File(...),
    infill: str = Form("10%"),
    layer_height: float = Form(0.2),
    walls: int = Form(2),
    supports: bool = Form(False),
    auto_orient: bool = Form(True),
    filament_density: float = Form(1.24),
    filament_diameter: float = Form(1.75),
) -> dict:
    filename = Path(file.filename or "model.stl").name
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Upload an .stl or .3mf file.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    settings = AppSettings.load()
    scratch_root = Path(settings.results_dir) / ".api_tmp"
    scratch_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="orca_upload_", dir=scratch_root) as tmp:
        model_path = Path(tmp) / filename
        model_path.write_bytes(data)
        try:
            return await asyncio.to_thread(
                _run_estimate_sync,
                model_path,
                filename,
                infill=infill,
                layer_height=layer_height,
                walls=walls,
                supports=supports,
                auto_orient=auto_orient,
                filament_density=filament_density,
                filament_diameter=filament_diameter,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
