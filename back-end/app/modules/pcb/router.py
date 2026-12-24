"""PCB Gerber Analysis, STL Generation, and Commercial Router."""
import io
import uuid
import zipfile
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Annotated, List, Optional, Dict, Tuple
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_user, require_roles
from app.modules.auth.models import User, UserRole
from app.modules.commercial.models import (
    Quotation,
    QuotationItem,
    QuotationStatus,
    Order,
    OrderItem,
    OrderStatus,
    PaymentStatus,
    BusinessSetting,
)
from app.modules.commercial.schemas import QuotationResponse, OrderResponse
from app.modules.commercial.router import get_next_quotation_number, get_next_order_number
from app.modules.pcb.gerber_engine import GerberEngine
from app.modules.pcb.schemas import (
    PCBAnalysisResponse,
    PCBQuotationRequest,
    PCBOrderRequest,
    GeneratePCBSTLRequest,
    DrillHole,
    CopperPad,
    UpdateMillingRateRequest,
    MillingRateResponse,
)

router = APIRouter(prefix="/pcb", tags=["PCB & Gerber Engineering"])

DEFAULT_PCB_MILLING_RATE = Decimal("15.00")


async def get_internal_milling_rate(db: AsyncSession) -> Tuple[Decimal, Optional[BusinessSetting]]:
    """Retrieve the business's internally configured PCB milling rate (LKR/cm²)."""
    res = await db.execute(select(BusinessSetting).where(BusinessSetting.key == "pcb_milling_rate_per_cm2"))
    setting = res.scalar_one_or_none()
    if setting and setting.value:
        try:
            return Decimal(setting.value), setting
        except Exception:
            return DEFAULT_PCB_MILLING_RATE, setting
    return DEFAULT_PCB_MILLING_RATE, setting


@router.get("/settings/milling-rate", response_model=MillingRateResponse)
async def get_configured_milling_rate(
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Retrieve the current internally configured milling rate (LKR/cm²)."""
    rate, setting = await get_internal_milling_rate(db)
    return MillingRateResponse(
        rate_per_cm2_lkr=rate,
        milling_rate_per_cm2_lkr=rate,
        manufacturing_mode="Single-Sided CNC Copper-Clad Board Milling",
        description=setting.description if setting else "CNC Single-Sided PCB Milling Rate in LKR per cm²",
        updated_at=setting.updated_at if setting else None,
        updated_by=setting.updated_by if setting else None,
    )


@router.put("/settings/milling-rate", response_model=MillingRateResponse)
async def update_configured_milling_rate(
    payload: UpdateMillingRateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Exclusively allow authorized founders to adjust the internal PCB milling rate."""
    res = await db.execute(select(BusinessSetting).where(BusinessSetting.key == "pcb_milling_rate_per_cm2"))
    setting = res.scalar_one_or_none()
    if not setting:
        setting = BusinessSetting(
            key="pcb_milling_rate_per_cm2",
            value=str(payload.rate_per_cm2_lkr),
            description="CNC Single-Sided PCB Milling Rate in LKR per cm²",
            updated_by=current_user.full_name,
        )
        db.add(setting)
    else:
        setting.value = str(payload.rate_per_cm2_lkr)
        setting.updated_by = current_user.full_name
        setting.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(setting)
    return MillingRateResponse(
        rate_per_cm2_lkr=Decimal(setting.value),
        milling_rate_per_cm2_lkr=Decimal(setting.value),
        manufacturing_mode="Single-Sided CNC Copper-Clad Board Milling",
        description=setting.description,
        updated_at=setting.updated_at,
        updated_by=setting.updated_by,
    )


@router.post("/upload-and-analyze", response_model=PCBAnalysisResponse)
async def upload_and_analyze_pcb(
    files: List[UploadFile] = File(...),
    rate_per_cm2_lkr: Optional[Decimal] = Form(None),
    pcb_thickness_mm: float = Form(1.6),
    solder_mask_color: str = Form("Bare Copper CNC"),
    db: Annotated[AsyncSession, Depends(get_db)] = None,
):
    """
    Accepts one ZIP archive or a set of Gerber files (.gm1/.gko, .gtl, .gbl, .drl).
    Calculates surface area (cm²) and computes single-sided CNC milling price using
    the internally configured business rate. Customers cannot override the internal rate.
    Rejects double-sided PCB designs.
    """
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No Gerber or drill files were provided.",
        )

    # Always enforce internal business rate from database
    configured_rate = DEFAULT_PCB_MILLING_RATE
    if db:
        configured_rate, _ = await get_internal_milling_rate(db)

    extracted: Dict[str, Tuple[str, str]] = {}
    primary_name = "PCB_Design"

    for file_item in files:
        raw_bytes = await file_item.read()
        filename = file_item.filename or "unknown.gbr"
        if primary_name == "PCB_Design" and not filename.endswith((".zip", ".tar")):
            primary_name = filename.rsplit(".", 1)[0]

        if zipfile.is_zipfile(io.BytesIO(raw_bytes)):
            primary_name = filename.rsplit(".", 1)[0]
            zip_extracted = GerberEngine.identify_and_extract_files(raw_bytes, filename)
            extracted.update(zip_extracted)
        else:
            try:
                content_str = raw_bytes.decode("utf-8", errors="ignore")
            except Exception:
                continue

            lower_name = filename.lower()
            layer_type = GerberEngine._classify_filename(lower_name, content_str)
            if not layer_type:
                if any(ext in lower_name for ext in [".gm1", ".gm2", ".gko", ".outline", "edge"]):
                    layer_type = "outline"
                elif any(ext in lower_name for ext in [".drl", ".xln", "drill"]):
                    layer_type = "drill"
                elif any(ext in lower_name for ext in [".gtl", ".top", "f_cu"]):
                    layer_type = "top_copper"
                elif any(ext in lower_name for ext in [".gbl", ".bot", "b_cu"]):
                    layer_type = "bottom_copper"
                else:
                    layer_type = "top_copper"

            extracted[layer_type] = (filename, content_str)

    if not extracted:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not extract any valid RS-274X Gerber or Excellon drill layers from the uploaded package.",
        )

    try:
        analysis = GerberEngine.analyze_pcb_package(
            files=extracted,
            rate_per_cm2_lkr=configured_rate,
            pcb_thickness_mm=pcb_thickness_mm,
        )
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve),
        )

    return PCBAnalysisResponse(
        board_name=primary_name,
        width_mm=analysis["width_mm"],
        length_mm=analysis["length_mm"],
        thickness_mm=analysis["thickness_mm"],
        area_cm2=analysis["area_cm2"],
        layer_count=analysis["layer_count"],
        hole_count=analysis["hole_count"],
        top_pad_count=analysis["top_pad_count"],
        bottom_pad_count=analysis["bottom_pad_count"],
        rate_per_cm2_lkr=analysis["rate_per_cm2_lkr"],
        calculated_price_lkr=analysis["calculated_price_lkr"],
        formula_applied=analysis["formula_applied"],
        identified_layers=analysis["identified_layers"],
        drills=[DrillHole(**d) for d in analysis["drills"]],
        top_pads=[CopperPad(**p) for p in analysis["top_pads"]],
        bottom_pads=[CopperPad(**p) for p in analysis["bottom_pads"]],
        top_layer_image_base64=analysis.get("top_layer_image_base64"),
        bottom_layer_image_base64=analysis.get("bottom_layer_image_base64"),
        outline_layer_image_base64=analysis.get("outline_layer_image_base64"),
        drill_layer_image_base64=analysis.get("drill_layer_image_base64"),
        drill_drawing_layer_image_base64=analysis.get("drill_drawing_layer_image_base64"),
        slot_count=analysis.get("slot_count", 0),
    )


@router.post("/sample-board", response_model=PCBAnalysisResponse)
async def generate_and_analyze_sample_board(
    rate_per_cm2_lkr: Optional[Decimal] = None,
    pcb_thickness_mm: float = 1.6,
    db: Annotated[AsyncSession, Depends(get_db)] = None,
):
    """
    Benchmark Test: Generates a standard 50x50mm single-sided PCB package
    with drill hits, SMD pads, and traces, and runs full CNC milling analysis.
    """
    configured_rate = DEFAULT_PCB_MILLING_RATE
    if db:
        configured_rate, _ = await get_internal_milling_rate(db)
    elif rate_per_cm2_lkr is not None:
        configured_rate = rate_per_cm2_lkr

    sample_zip = GerberEngine.generate_sample_pcb_package()
    extracted = GerberEngine.identify_and_extract_files(sample_zip, "Benchmark_PCB.zip")
    analysis = GerberEngine.analyze_pcb_package(
        files=extracted,
        rate_per_cm2_lkr=configured_rate,
        pcb_thickness_mm=pcb_thickness_mm,
    )

    return PCBAnalysisResponse(
        board_name="Benchmark_50x50mm_SingleLayer",
        width_mm=analysis["width_mm"],
        length_mm=analysis["length_mm"],
        thickness_mm=analysis["thickness_mm"],
        area_cm2=analysis["area_cm2"],
        layer_count=analysis["layer_count"],
        hole_count=analysis["hole_count"],
        top_pad_count=analysis["top_pad_count"],
        bottom_pad_count=analysis["bottom_pad_count"],
        rate_per_cm2_lkr=analysis["rate_per_cm2_lkr"],
        calculated_price_lkr=analysis["calculated_price_lkr"],
        formula_applied=analysis["formula_applied"],
        identified_layers=analysis["identified_layers"],
        drills=[DrillHole(**d) for d in analysis["drills"]],
        top_pads=[CopperPad(**p) for p in analysis["top_pads"]],
        bottom_pads=[CopperPad(**p) for p in analysis["bottom_pads"]],
        top_layer_image_base64=analysis.get("top_layer_image_base64"),
        bottom_layer_image_base64=analysis.get("bottom_layer_image_base64"),
        outline_layer_image_base64=analysis.get("outline_layer_image_base64"),
        drill_layer_image_base64=analysis.get("drill_layer_image_base64"),
        drill_drawing_layer_image_base64=analysis.get("drill_drawing_layer_image_base64"),
        slot_count=analysis.get("slot_count", 0),
    )


@router.post("/generate-stl")
async def generate_pcb_stl_model(payload: GeneratePCBSTLRequest):
    """
    Generates a 3D binary STL mesh for the PCB substrate and elevated pads.
    """
    stl_bytes = GerberEngine.generate_pcb_stl(
        width_mm=payload.width_mm,
        length_mm=payload.length_mm,
        thickness_mm=payload.thickness_mm,
        drills=payload.drills,
        pads=payload.pads,
    )

    return Response(
        content=stl_bytes,
        media_type="model/stl",
        headers={
            "Content-Disposition": 'attachment; filename="pcb_board.stl"',
            "Content-Length": str(len(stl_bytes)),
        },
    )


@router.post("/quotation", response_model=QuotationResponse, status_code=status.HTTP_201_CREATED)
async def create_quotation_from_pcb(
    payload: PCBQuotationRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Generates an estimated quotation for single-sided CNC PCB milling. Open to guests and registered customers."""
    if not payload.customer_name or not payload.customer_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer name is required.")
    if not payload.customer_email and not payload.customer_phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one contact method (email or phone) is required.")

    configured_rate, _ = await get_internal_milling_rate(db)
    quote_number = await get_next_quotation_number(db)
    now = datetime.now(timezone.utc)
    valid_until = now + timedelta(days=14)

    # Calculate price using internal rate (min 500 LKR)
    calc_unit_price = Decimal(str(payload.area_cm2)) * configured_rate
    unit_price = max(Decimal("500.00"), calc_unit_price).quantize(Decimal("0.01"))
    total_price = (unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))

    tech_details = {
        "board_name": payload.board_name,
        "width_mm": payload.width_mm,
        "length_mm": payload.length_mm,
        "thickness_mm": payload.thickness_mm,
        "area_cm2": payload.area_cm2,
        "milling_area_cm2": payload.area_cm2,
        "layer_count": 1,
        "rate_per_cm2_lkr": str(configured_rate),
        "estimated_milling_cost_lkr": str(unit_price),
        "solder_mask_color": "Bare Copper CNC",
        "manufacturing": "Single-Sided CNC Copper-Clad Board Milling",
    }

    quotation = Quotation(
        id=str(uuid.uuid4()),
        quotation_number=quote_number,
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email,
        status=QuotationStatus.DRAFT.value,
        subtotal_lkr=total_price,
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=total_price,
        estimated_amount_lkr=total_price,
        final_amount_lkr=None,
        price_revisions=[],
        technical_details=tech_details,
        estimate_notice="Notice: This quotation is an initial estimate. The final price may change after technical toolpath and machining review.",
        valid_until=valid_until,
        notes=payload.notes,
        created_by_partner=current_user.full_name if current_user else "Guest Checkout",
        created_at=now,
    )
    db.add(quotation)
    await db.flush()

    item = QuotationItem(
        id=str(uuid.uuid4()),
        quotation_id=quotation.id,
        slicing_job_id=None,
        title=f"Single-Sided PCB Milling: {payload.board_name}",
        description=(
            f"CNC Circuit Milling on Single-Sided Copper-Clad FR4: {payload.width_mm}×{payload.length_mm} mm ({payload.area_cm2} cm²)"
        ),
        material="FR4 Copper-Clad (Single-Sided CNC)",
        layer_height_mm=Decimal(str(payload.thickness_mm)),
        filament_grams=Decimal(str(payload.area_cm2)),
        estimated_hours=Decimal("2.00"),
        quantity=payload.quantity,
        unit_price_lkr=unit_price,
        total_price_lkr=total_price,
    )
    db.add(item)
    await db.commit()
    await db.refresh(quotation)

    return quotation


@router.post("/order", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order_from_pcb(
    payload: PCBOrderRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Queues a single-sided PCB fabrication request. Open to guests and registered customers."""
    if not payload.customer_name or not payload.customer_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer name is required.")
    if not payload.customer_email and not payload.customer_phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one contact method (email or phone) is required.")

    configured_rate, _ = await get_internal_milling_rate(db)
    order_number = await get_next_order_number(db)
    now = datetime.now(timezone.utc)

    calc_unit_price = Decimal(str(payload.area_cm2)) * configured_rate
    unit_price = max(Decimal("500.00"), calc_unit_price).quantize(Decimal("0.01"))
    total_price = (unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))

    tech_details = {
        "board_name": payload.board_name,
        "width_mm": payload.width_mm,
        "length_mm": payload.length_mm,
        "thickness_mm": payload.thickness_mm,
        "area_cm2": payload.area_cm2,
        "milling_area_cm2": payload.area_cm2,
        "layer_count": 1,
        "rate_per_cm2_lkr": str(configured_rate),
        "estimated_milling_cost_lkr": str(unit_price),
        "solder_mask_color": "Bare Copper CNC",
        "manufacturing": "Single-Sided CNC Copper-Clad Board Milling",
    }

    order = Order(
        id=str(uuid.uuid4()),
        order_number=order_number,
        order_type="PCB_PRINTING",
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email,
        status=OrderStatus.QUEUED.value,
        payment_status=PaymentStatus.UNPAID.value,
        paid_amount_lkr=Decimal("0.00"),
        payment_method=None,
        payment_collected_by=None,
        paid_at=None,
        estimated_amount_lkr=total_price,
        total_amount_lkr=total_price,
        final_amount_lkr=None,
        price_revisions=[],
        technical_details=tech_details,
        notes=payload.notes,
        assigned_partner=payload.assigned_partner or "Janitha",
        created_at=now,
    )
    db.add(order)
    await db.flush()

    item = OrderItem(
        id=str(uuid.uuid4()),
        order_id=order.id,
        slicing_job_id=None,
        title=f"Single-Sided PCB Milling: {payload.board_name}",
        description=(
            f"Size: {payload.width_mm}×{payload.length_mm} mm ({payload.area_cm2} cm²), Single-Sided FR4 CNC Milling"
        ),
        material="FR-4 Copper-Clad (Single-Sided CNC)",
        layer_height_mm=Decimal(str(payload.thickness_mm)),
        filament_grams=Decimal(str(payload.area_cm2)),
        estimated_hours=Decimal("2.00"),
        quantity=payload.quantity,
        unit_price_lkr=unit_price,
        total_price_lkr=total_price,
    )
    db.add(item)
    await db.commit()
    await db.refresh(order)

    return order
