"""3D Printing API Router for STL Slicing and Price Estimation."""
import hashlib
import logging
import math
import uuid
import struct
from decimal import Decimal
from typing import Annotated, List, Optional
import httpx
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException, status
from fastapi.responses import Response, PlainTextResponse
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_user
from app.core.storage import get_storage
from app.modules.auth.models import User, UserRole
from app.modules.printing_3d.models import CadModel, SlicingJob
from app.modules.printing_3d.schemas import (
    DimensionsMM,
    SliceEstimatePublicResponse,
    SliceEstimateResponse,
    SlicingJobPublicListItem,
    SlicingJobListItem,
)
from app.config import settings
from app.modules.printing_3d.stl_engine import STLEngine
from app.modules.printing_3d.pricing_engine import calculate_fdm_price, DEFAULT_RATE_PER_GRAM_LKR

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/3d-printing", tags=["FDM 3D Printing & STL Slicing"])


_MANUAL_QUOTE_MESSAGE = (
    "This 3D model is too large or complex for instant automated estimation. "
    "Please request a manual quote and our team will get back to you shortly."
)


def _raise_manual_quote_required(reason: str) -> None:
    logger.warning("Manual quote required: %s", reason)
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "MANUAL_QUOTE_REQUIRED",
            "message": _MANUAL_QUOTE_MESSAGE,
        },
    )


async def _slice_via_orca_api(
    *,
    file_bytes: bytes,
    filename: str,
    mesh_meta: dict,
    layer_height: float,
    infill_percentage: int,
    material: str,
    support_enabled: bool,
) -> Optional[dict]:
    """Call external OrcaSlicer estimate API if configured.

    Raises HTTP 422 (MANUAL_QUOTE_REQUIRED) if the file exceeds safe memory guards
    or if OrcaSlicer fails/times out/OOMs, so customers never receive inaccurate fallback quotes.
    """
    if not settings.ORCA_API_URL:
        return None
    if len(file_bytes) > settings.ORCA_API_MAX_FILE_BYTES:
        _raise_manual_quote_required(
            f"{filename} size {len(file_bytes)} bytes > {settings.ORCA_API_MAX_FILE_BYTES} limit"
        )
    tri_count = int(mesh_meta.get("triangle_count") or 0)
    if tri_count > settings.ORCA_API_MAX_TRIANGLES:
        _raise_manual_quote_required(
            f"{filename} triangles {tri_count} > {settings.ORCA_API_MAX_TRIANGLES} limit"
        )

    url = f"{settings.ORCA_API_URL.rstrip('/')}/estimate"
    lh = 0.10 if abs(float(layer_height) - 0.10) < 0.05 else 0.20
    try:
        async with httpx.AsyncClient(timeout=settings.ORCA_API_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                url,
                files={"file": (filename, file_bytes, "application/octet-stream")},
                data={
                    "infill": f"{int(infill_percentage)}%",
                    "layer_height": str(lh),
                    "walls": "2",
                    "supports": "true" if support_enabled else "false",
                    "auto_orient": "true",
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        _raise_manual_quote_required(f"OrcaSlicer API failed for {filename}: {exc}")

    weight_g = float(data["weight_g"])
    support_g = float(data.get("support_weight_g") or 0.0)
    length_mm = float(data.get("filament_length_mm") or 0.0)
    duration_s = int(round(float(data.get("print_time_s") or 0.0)))
    density = 1.24
    layer_count = int(data["layer_count"]) if data.get("layer_count") else max(
        1, int(math.ceil(mesh_meta.get("dim_z_mm", lh) / lh))
    )
    return {
        "layer_count": layer_count,
        "layer_height_mm": lh,
        "infill_percentage": infill_percentage,
        "material": material or "PLA+",
        "filament_grams": Decimal(str(round(weight_g, 2))),
        "filament_length_mm": Decimal(str(round(length_mm, 1))),
        "estimated_duration_seconds": duration_s,
        "plastic_volume_cm3": round(weight_g / density, 3),
        "support_volume_cm3": round(support_g / density, 3),
        "support_grams": Decimal(str(round(support_g, 2))),
        "has_supports": support_g > 0.0,
    }


def _is_founder_or_staff(user: Optional[User]) -> bool:
    return bool(
        user and user.role in (UserRole.FOUNDER.value, UserRole.SUPER_ADMIN.value, UserRole.ACCOUNTANT.value)
    )


def _serialize_slice_response(
    *,
    is_staff: bool,
    slicing_job: SlicingJob,
    cad_model: CadModel,
    geometry: dict,
    telemetry: dict,
    pricing: dict,
    layer_height: float,
    infill_percentage: int,
    material: str,
    effective_rate: Decimal,
) -> dict:
    common = {
        "job_id": slicing_job.id,
        "cad_model_id": cad_model.id,
        "filename": cad_model.original_filename,
        "dimensions_mm": DimensionsMM(
            x=geometry["dim_x_mm"],
            y=geometry["dim_y_mm"],
            z=geometry["dim_z_mm"],
        ),
        "volume_cm3": Decimal(str(geometry["volume_cm3"])),
        "triangle_count": geometry["triangle_count"],
        "layer_height_mm": Decimal(str(layer_height)),
        "infill_percentage": infill_percentage,
        "material": material,
        "support_enabled": telemetry.get("has_supports", False),
        "has_supports": telemetry.get("has_supports", False),
        "support_grams": telemetry.get("support_grams", Decimal("0.00")),
        "support_volume_cm3": Decimal(str(telemetry.get("support_volume_cm3", 0.0))),
        "filament_used_grams": telemetry["filament_grams"],
        "filament_used_length_mm": telemetry["filament_length_mm"],
        "estimated_duration_seconds": telemetry["estimated_duration_seconds"],
        "estimated_duration_formatted": pricing["duration_formatted"],
        "layer_count": telemetry["layer_count"],
        "gcode_download_url": f"/api/v1/3d-printing/gcode/{slicing_job.id}",
        "created_at": slicing_job.created_at,
    }
    if is_staff:
        return SliceEstimateResponse(
            **common,
            rate_per_gram_lkr=effective_rate,
            calculated_price_lkr=Decimal(str(pricing["calculated_price_lkr"])),
            suggested_price_lkr=Decimal(str(pricing["calculated_price_lkr"])),
            formula_applied=pricing["formula_applied"],
        ).model_dump(mode="json")
    return SliceEstimatePublicResponse(**common).model_dump(mode="json")


@router.post("/upload-and-slice")
async def upload_and_slice_stl(
    file: UploadFile = File(...),
    layer_height: float = Form(0.20),
    infill_percentage: int = Form(20),
    material: str = Form("PLA+"),
    support_enabled: bool = Form(False),
    rate_per_gram: Optional[float] = Form(None),
    db: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """
    Upload an .STL file and slice it with FDM parameters.
    Public users & customers receive ONLY weight (grams) and print time — zero price/rate/cost fields.
    Internal suggested pricing is computed and stored for founders only.
    """
    is_staff = _is_founder_or_staff(current_user)
    effective_rate = (
        Decimal(str(rate_per_gram))
        if (is_staff and rate_per_gram is not None and rate_per_gram > 0)
        else DEFAULT_RATE_PER_GRAM_LKR
    )
    if not file.filename.lower().endswith(".stl"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .stl 3D model files are supported by this endpoint.",
        )

    file_bytes = await file.read()
    if len(file_bytes) < 84:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is too small or not a valid STL file.",
        )

    # Compute SHA-256
    sha256 = hashlib.sha256(file_bytes).hexdigest()

    # Save to storage
    storage = get_storage()
    file_id = str(uuid.uuid4())
    stored_path = f"cad_models/{file_id}_{file.filename}"
    await storage.save(stored_path, file_bytes)

    # 1. Fast pre-check when OrcaSlicer API is enabled (avoid parsing huge STLs needlessly)
    if settings.ORCA_API_URL and len(file_bytes) > settings.ORCA_API_MAX_FILE_BYTES:
        _raise_manual_quote_required(
            f"{file.filename} size {len(file_bytes)} bytes > {settings.ORCA_API_MAX_FILE_BYTES} limit"
        )

    # 2. Parse STL geometry (Dimensions, Volume, Surface Area)
    try:
        geometry = STLEngine.parse_stl(file_bytes)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse 3D mesh: {str(e)}",
        )

    # 2. Slice Model (prefer OrcaSlicer API if configured, fall back to STLEngine)
    telemetry = await _slice_via_orca_api(
        file_bytes=file_bytes,
        filename=file.filename,
        mesh_meta=geometry,
        layer_height=layer_height,
        infill_percentage=infill_percentage,
        material=material,
        support_enabled=support_enabled,
    )
    if telemetry is None:
        telemetry = STLEngine.slice_model(
            mesh_meta=geometry,
            layer_height_mm=layer_height,
            infill_percentage=infill_percentage,
            material=material,
            support_enabled=support_enabled,
        )

    # 3. Calculate internal suggested price (stored for founders only; hidden from customers)
    pricing = calculate_fdm_price(
        filament_grams=telemetry["filament_grams"],
        duration_seconds=telemetry["estimated_duration_seconds"],
        rate_per_gram=effective_rate,
    )

    # 4. Generate G-Code Preview & Save
    gcode_str = STLEngine.generate_gcode_preview(
        filename=file.filename,
        telemetry=telemetry,
        dimensions=geometry,
    )
    gcode_path = f"gcodes/{file_id}_{file.filename}.gcode"
    await storage.save(gcode_path, gcode_str.encode("utf-8"))

    # 5. Persist to Database
    cad_model = CadModel(
        id=file_id,
        original_filename=file.filename,
        stored_file_path=stored_path,
        file_format="STL",
        file_size_bytes=len(file_bytes),
        sha256_hash=sha256,
        bounding_box_x_mm=Decimal(str(geometry["dim_x_mm"])),
        bounding_box_y_mm=Decimal(str(geometry["dim_y_mm"])),
        bounding_box_z_mm=Decimal(str(geometry["dim_z_mm"])),
        mesh_volume_cm3=Decimal(str(geometry["volume_cm3"])),
        triangle_count=geometry["triangle_count"],
    )
    db.add(cad_model)
    await db.flush()

    job_id = str(uuid.uuid4())
    slicing_job = SlicingJob(
        id=job_id,
        cad_model_id=cad_model.id,
        layer_height_mm=Decimal(str(layer_height)),
        infill_percentage=infill_percentage,
        material_type=material,
        support_enabled=support_enabled,
        filament_used_grams=telemetry["filament_grams"],
        filament_used_length_mm=telemetry["filament_length_mm"],
        estimated_duration_seconds=telemetry["estimated_duration_seconds"],
        layer_count=telemetry["layer_count"],
        gcode_file_path=gcode_path,
        rate_per_gram_lkr=effective_rate,
        calculated_price_lkr=pricing["calculated_price_lkr"],
        pricing_breakdown=pricing,
        status="COMPLETED",
    )
    db.add(slicing_job)
    await db.commit()

    return _serialize_slice_response(
        is_staff=is_staff,
        slicing_job=slicing_job,
        cad_model=cad_model,
        geometry=geometry,
        telemetry=telemetry,
        pricing=pricing,
        layer_height=layer_height,
        infill_percentage=infill_percentage,
        material=material,
        effective_rate=effective_rate,
    )


@router.post("/sample-cube")
async def generate_and_slice_sample_cube(
    size_mm: float = 20.0,
    layer_height: float = 0.20,
    infill_percentage: int = 20,
    material: str = "PLA+",
    rate_per_gram: Optional[float] = None,
    db: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """
    Generate and slice a standard 20mm calibration cube STL directly on the server.
    Public users & customers receive ONLY weight and print time; founders also see suggested price.
    """
    is_staff = _is_founder_or_staff(current_user)
    effective_rate = (
        Decimal(str(rate_per_gram))
        if (is_staff and rate_per_gram is not None and rate_per_gram > 0)
        else DEFAULT_RATE_PER_GRAM_LKR
    )
    # Build standard 20mm cube binary STL in memory
    triangles = [
        ((0,0,0), (size_mm,0,0), (size_mm,size_mm,0)),
        ((0,0,0), (size_mm,size_mm,0), (0,size_mm,0)),
        ((0,0,size_mm), (size_mm,size_mm,size_mm), (size_mm,0,size_mm)),
        ((0,0,size_mm), (0,size_mm,size_mm), (size_mm,size_mm,size_mm)),
        ((0,0,0), (size_mm,0,size_mm), (size_mm,0,0)),
        ((0,0,0), (0,0,size_mm), (size_mm,0,size_mm)),
        ((0,size_mm,0), (size_mm,size_mm,0), (size_mm,size_mm,size_mm)),
        ((0,size_mm,0), (size_mm,size_mm,size_mm), (0,size_mm,size_mm)),
        ((0,0,0), (0,size_mm,0), (0,size_mm,size_mm)),
        ((0,0,0), (0,size_mm,size_mm), (0,0,size_mm)),
        ((size_mm,0,0), (size_mm,size_mm,size_mm), (size_mm,size_mm,0)),
        ((size_mm,0,0), (size_mm,0,size_mm), (size_mm,size_mm,size_mm)),
    ]

    header = b"VisionCraft 20mm Calibration Cube STL" + b"\x00" * (80 - len("VisionCraft 20mm Calibration Cube STL"))
    cube_bytes = bytearray(header)
    cube_bytes.extend(struct.pack("<I", len(triangles)))
    for v1, v2, v3 in triangles:
        cube_bytes.extend(struct.pack("<3f", 0.0, 0.0, 0.0))
        cube_bytes.extend(struct.pack("<3f", *v1))
        cube_bytes.extend(struct.pack("<3f", *v2))
        cube_bytes.extend(struct.pack("<3f", *v3))
        cube_bytes.extend(struct.pack("<H", 0))

    file_bytes = bytes(cube_bytes)
    file_id = str(uuid.uuid4())
    filename = f"Calibration_Cube_{int(size_mm)}mm.stl"
    sha256 = hashlib.sha256(file_bytes).hexdigest()

    storage = get_storage()
    stored_path = f"cad_models/{file_id}_{filename}"
    await storage.save(stored_path, file_bytes)

    geometry = STLEngine.parse_stl(file_bytes)
    telemetry = STLEngine.slice_model(
        mesh_meta=geometry,
        layer_height_mm=layer_height,
        infill_percentage=infill_percentage,
        material=material,
        support_enabled=False,
    )
    pricing = calculate_fdm_price(
        filament_grams=telemetry["filament_grams"],
        duration_seconds=telemetry["estimated_duration_seconds"],
        rate_per_gram=effective_rate,
    )
    gcode_str = STLEngine.generate_gcode_preview(
        filename=filename,
        telemetry=telemetry,
        dimensions=geometry,
    )
    gcode_path = f"gcodes/{file_id}_{filename}.gcode"
    await storage.save(gcode_path, gcode_str.encode("utf-8"))

    cad_model = CadModel(
        id=file_id,
        original_filename=filename,
        stored_file_path=stored_path,
        file_format="STL",
        file_size_bytes=len(file_bytes),
        sha256_hash=sha256,
        bounding_box_x_mm=Decimal(str(geometry["dim_x_mm"])),
        bounding_box_y_mm=Decimal(str(geometry["dim_y_mm"])),
        bounding_box_z_mm=Decimal(str(geometry["dim_z_mm"])),
        mesh_volume_cm3=Decimal(str(geometry["volume_cm3"])),
        triangle_count=geometry["triangle_count"],
    )
    db.add(cad_model)
    await db.flush()

    job_id = str(uuid.uuid4())
    slicing_job = SlicingJob(
        id=job_id,
        cad_model_id=cad_model.id,
        layer_height_mm=Decimal(str(layer_height)),
        infill_percentage=infill_percentage,
        material_type=material,
        support_enabled=False,
        filament_used_grams=telemetry["filament_grams"],
        filament_used_length_mm=telemetry["filament_length_mm"],
        estimated_duration_seconds=telemetry["estimated_duration_seconds"],
        layer_count=telemetry["layer_count"],
        gcode_file_path=gcode_path,
        rate_per_gram_lkr=effective_rate,
        calculated_price_lkr=pricing["calculated_price_lkr"],
        pricing_breakdown=pricing,
        status="COMPLETED",
    )
    db.add(slicing_job)
    await db.commit()

    return _serialize_slice_response(
        is_staff=is_staff,
        slicing_job=slicing_job,
        cad_model=cad_model,
        geometry=geometry,
        telemetry=telemetry,
        pricing=pricing,
        layer_height=layer_height,
        infill_percentage=infill_percentage,
        material=material,
        effective_rate=effective_rate,
    )


@router.get("/jobs")
async def list_slicing_jobs(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """List recent slicing jobs. Price is included for founders/staff only."""
    is_staff = _is_founder_or_staff(current_user)
    query = (
        select(SlicingJob)
        .options(selectinload(SlicingJob.cad_model))
        .order_by(desc(SlicingJob.created_at))
        .limit(20)
    )
    res = await db.execute(query)
    jobs = res.scalars().all()

    items = []
    for j in jobs:
        hours = j.estimated_duration_seconds // 3600
        mins = (j.estimated_duration_seconds % 3600) // 60
        duration_str = f"{hours}h {mins}m" if hours > 0 else f"{mins}m"

        base = {
            "id": j.id,
            "filename": j.cad_model.original_filename if j.cad_model else "Model.stl",
            "material": j.material_type,
            "infill_percentage": j.infill_percentage,
            "filament_grams": j.filament_used_grams,
            "duration_formatted": duration_str,
            "created_at": j.created_at,
        }
        if is_staff:
            items.append(
                SlicingJobListItem(**base, price_lkr=j.calculated_price_lkr).model_dump(mode="json")
            )
        else:
            items.append(SlicingJobPublicListItem(**base).model_dump(mode="json"))
    return items


@router.get("/models/{cad_model_id}/stl")
async def get_model_stl(
    cad_model_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Serve the raw .stl binary for interactive WebGL 3D rendering."""
    res = await db.execute(select(CadModel).where(CadModel.id == cad_model_id))
    model = res.scalar_one_or_none()
    if not model or not model.stored_file_path:
        raise HTTPException(status_code=404, detail="CAD Model file not found.")

    storage = get_storage()
    if not await storage.exists(model.stored_file_path):
        raise HTTPException(status_code=404, detail="STL file does not exist in storage.")

    content = await storage.read(model.stored_file_path)
    return Response(
        content=content,
        media_type="application/sla",
        headers={"Content-Disposition": f'inline; filename="{model.original_filename}"'},
    )


@router.get("/gcode/{job_id}")
async def download_gcode(
    job_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Download the generated G-code file for a slicing job."""
    res = await db.execute(
        select(SlicingJob)
        .options(selectinload(SlicingJob.cad_model))
        .where(SlicingJob.id == job_id)
    )
    job = res.scalar_one_or_none()
    if not job or not job.gcode_file_path:
        raise HTTPException(status_code=404, detail="G-code file not found for this job.")

    storage = get_storage()
    if not await storage.exists(job.gcode_file_path):
        raise HTTPException(status_code=404, detail="G-code file does not exist on disk.")

    content = await storage.read(job.gcode_file_path)
    filename = f"{job.cad_model.original_filename if job.cad_model else 'model'}.gcode"

    return Response(
        content=content,
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

