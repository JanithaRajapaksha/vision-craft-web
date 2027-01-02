"""Commercial Router: Quotations, Orders, and Slicing integration."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select, func, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_user, require_roles
from app.core.demo import assert_not_demo_slicing_job_for_production_queue
from app.core.email import (
    EmailConfigurationError,
    EmailDeliveryError,
    EmailService,
    validate_email_address,
)
from app.modules.accounting.models import Account
from app.modules.auth.models import User, UserRole
from app.modules.printing_3d.models import SlicingJob, CadModel
from app.modules.founders.models import Founder, CustomerPaymentReceipt, SharedEvent, SharedEventKind
from app.modules.founders.posting_service import (
    post_shared_event,
    revenue_account_code_for_order_type,
    reverse_shared_event,
    today_colombo,
)
from app.modules.commercial.models import (
    Quotation,
    QuotationItem,
    QuotationStatus,
    Invoice,
    InvoiceStatus,
    Order,
    OrderItem,
    OrderStatus,
    PaymentStatus,
    EmailLog,
    EmailType,
    EmailDeliveryStatus,
)
from app.modules.commercial.schemas import (
    CreateQuoteFromSliceRequest,
    CreateOrderFromSliceRequest,
    CreateCustomerInquiryRequest,
    DirectPaymentRequest,
    ReviseQuotationPriceRequest,
    ConfirmPriceRequest,
    GenerateInvoiceRequest,
    InvoiceResponse,
    PaymentReceiptResponse,
    RecordPaymentRequest,
    UpdateOrderStatusRequest,
    VoidPaymentRequest,
    QuotationResponse,
    OrderResponse,
    EmailLogResponse,
    EmailStatusResponse,
    EmailSendResponse,
)

router = APIRouter(prefix="/commercial", tags=["Commercial: Quotations & Orders"])

_INTERNAL_TECH_KEYS = frozenset({
    "rate_per_gram_lkr",
    "rate_per_cm2_lkr",
    "suggested_price_lkr",
    "suggested_unit_price_lkr",
    "estimated_price_lkr",
    "estimated_milling_cost_lkr",
    "formula_applied",
    "pricing_breakdown",
    "discount_lkr",
    "discount",
    "milling_rate_lkr",
    "cost_lkr",
})


def _is_staff_user(user: Optional[User]) -> bool:
    return bool(
        user and user.role in (UserRole.FOUNDER.value, UserRole.SUPER_ADMIN.value, UserRole.ACCOUNTANT.value)
    )


def _format_duration_compact(seconds: int) -> str:
    hours = max(0, int(seconds)) // 3600
    mins = (max(0, int(seconds)) % 3600) // 60
    return f"{hours}h {mins}m" if hours > 0 else f"{mins}m"


def _sanitize_technical_details(details: Optional[dict], is_staff: bool) -> dict:
    if not details:
        return {}
    if is_staff:
        return dict(details)
    return {
        k: v
        for k, v in details.items()
        if k not in _INTERNAL_TECH_KEYS
        and not any(tok in k.lower() for tok in ("rate_", "cost", "discount", "suggested_price", "estimated_price"))
    }


def _is_unquoted_3d_quotation(quote: Quotation) -> bool:
    if quote.final_amount_lkr is not None:
        return False
    tech = quote.technical_details or {}
    if tech.get("is_3d_print_request") or tech.get("is_pcb_request"):
        return True
    if any(getattr(it, "slicing_job_id", None) for it in (quote.items or [])):
        return True
    if quote.status == QuotationStatus.PENDING_REVIEW.value and (
        Decimal(str(quote.total_amount_lkr or 0)) <= Decimal("0.00")
    ):
        return True
    return False


def _is_unquoted_3d_order(order: Order) -> bool:
    if order.final_amount_lkr is not None:
        return False
    if order.order_type in ("3D_PRINTING", "PCB_PRINTING") and order.invoice_id is None:
        if order.status == "PENDING_REVIEW" or Decimal(str(order.total_amount_lkr or 0)) <= Decimal("0.00"):
            return True
    return False


def _serialize_invoice(inv: Invoice, is_staff: bool) -> dict:
    data = InvoiceResponse.model_validate(inv).model_dump(mode="json")
    if not is_staff:
        data.pop("discount_lkr", None)
        data.pop("subtotal_lkr", None)
    return data


def _serialize_quotation(quote: Quotation, is_staff: bool) -> dict:
    data = QuotationResponse.model_validate(quote).model_dump(mode="json")
    if is_staff:
        return data

    data["technical_details"] = _sanitize_technical_details(data.get("technical_details"), is_staff=False)
    # Never expose internal discounts, subtotals, rates, or revision history to customers
    data.pop("discount_lkr", None)
    data.pop("subtotal_lkr", None)
    data.pop("price_revisions", None)
    data.pop("estimated_amount_lkr", None)

    if data.get("invoice"):
        data["invoice"].pop("discount_lkr", None)
        data["invoice"].pop("subtotal_lkr", None)

    if _is_unquoted_3d_quotation(quote):
        data.pop("total_amount_lkr", None)
        data.pop("final_amount_lkr", None)
        data.pop("price_revision_notes", None)
        for it in data.get("items", []):
            it.pop("unit_price_lkr", None)
            it.pop("total_price_lkr", None)
    else:
        # After founder sends final price, customer sees only that final price (no internal unit rates/discounts)
        if quote.final_amount_lkr is not None:
            data["total_amount_lkr"] = str(Decimal(str(quote.final_amount_lkr)).quantize(Decimal("0.01")))
        for it in data.get("items", []):
            it.pop("unit_price_lkr", None)
            it.pop("total_price_lkr", None)
    return data


def _serialize_order(order: Order, is_staff: bool) -> dict:
    data = OrderResponse.model_validate(order).model_dump(mode="json")
    if is_staff:
        return data

    data["technical_details"] = _sanitize_technical_details(data.get("technical_details"), is_staff=False)
    data.pop("estimated_amount_lkr", None)
    data.pop("price_revisions", None)
    if data.get("invoice"):
        data["invoice"].pop("discount_lkr", None)
        data["invoice"].pop("subtotal_lkr", None)

    if _is_unquoted_3d_order(order):
        data.pop("total_amount_lkr", None)
        data.pop("final_amount_lkr", None)
        data.pop("paid_amount_lkr", None)
        for it in data.get("items", []):
            it.pop("unit_price_lkr", None)
            it.pop("total_price_lkr", None)
    else:
        for it in data.get("items", []):
            it.pop("unit_price_lkr", None)
            it.pop("total_price_lkr", None)
    return data


async def _resolve_unique_ref(db: AsyncSession, model, column, preferred: str) -> str:
    """Reuse the shared order number when available; otherwise allocate a fresh ORD-YYYY-XXXX."""
    existing = await db.execute(select(model.id).where(column == preferred))
    if existing.scalar_one_or_none() is None:
        return preferred
    return await get_next_order_number(db)


async def get_next_order_number(db: AsyncSession) -> str:
    """Allocate the next unified reference number (ORD-YYYY-XXXX) across quotes, orders, and invoices."""
    year = datetime.now(timezone.utc).year
    prefix = f"ORD-{year}-"
    max_seq = 0
    for column in (Order.order_number, Quotation.quotation_number, Invoice.invoice_number):
        rows = (await db.execute(select(column).where(column.like(f"{prefix}%")))).scalars().all()
        for val in rows:
            suffix = val[len(prefix):]
            if suffix.isdigit():
                max_seq = max(max_seq, int(suffix))
    return f"{prefix}{max_seq + 1:04d}"


async def get_next_quotation_number(db: AsyncSession) -> str:
    """Unified with order number so Quote -> Order -> Invoice share a single reference."""
    return await get_next_order_number(db)


async def get_next_invoice_number(db: AsyncSession) -> str:
    """Unified with order number so Quote -> Order -> Invoice share a single reference."""
    return await get_next_order_number(db)


@router.post("/quotations/from-slice", status_code=status.HTTP_201_CREATED)
async def create_quotation_from_slice(
    payload: CreateQuoteFromSliceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Create a 3D printing quote request from an FDM Slicing Job.

    Guests & customers submit an unpriced quote request (PENDING_REVIEW, no price fields returned).
    Internal suggested price from grams is stored inside technical_details for founders only.
    """
    is_staff = _is_staff_user(current_user)
    if not payload.customer_name or not payload.customer_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer name is required.")
    if not payload.customer_email and not payload.customer_phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one contact method (email or phone) is required.")

    job_query = select(SlicingJob).options(selectinload(SlicingJob.cad_model)).where(SlicingJob.id == payload.slicing_job_id)
    job_res = await db.execute(job_query)
    job = job_res.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Slicing job '{payload.slicing_job_id}' not found.",
        )

    quote_number = await get_next_quotation_number(db)
    now = datetime.now(timezone.utc)
    valid_until = now + timedelta(days=14)

    suggested_unit_price = Decimal(str(job.calculated_price_lkr)).quantize(Decimal("0.01"))
    suggested_total = (suggested_unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))
    hours = (Decimal(str(job.estimated_duration_seconds)) / Decimal("3600.0")).quantize(Decimal("0.01"))
    duration_formatted = _format_duration_compact(job.estimated_duration_seconds)

    item_title = payload.custom_title or f"3D Print: {job.cad_model.original_filename if job.cad_model else 'Model.stl'}"

    tech_details = {
        "is_3d_print_request": True,
        "cad_model_id": job.cad_model_id,
        "cad_filename": job.cad_model.original_filename if job.cad_model else "Model.stl",
        "dimensions_x_mm": str(job.cad_model.bounding_box_x_mm) if job.cad_model else "0",
        "dimensions_y_mm": str(job.cad_model.bounding_box_y_mm) if job.cad_model else "0",
        "dimensions_z_mm": str(job.cad_model.bounding_box_z_mm) if job.cad_model else "0",
        "volume_cm3": str(job.cad_model.mesh_volume_cm3) if job.cad_model else "0",
        "material": job.material_type,
        "layer_height_mm": str(job.layer_height_mm),
        "infill_percentage": job.infill_percentage,
        "quantity": payload.quantity,
        "filament_grams": str(job.filament_used_grams),
        "estimated_duration_seconds": job.estimated_duration_seconds,
        "estimated_duration_formatted": duration_formatted,
        "estimated_hours": str(hours),
        # Internal pricing fields (stripped from all customer/public API responses)
        "rate_per_gram_lkr": str(job.rate_per_gram_lkr),
        "suggested_unit_price_lkr": str(suggested_unit_price),
        "suggested_price_lkr": str(suggested_total),
    }

    quotation = Quotation(
        id=str(uuid.uuid4()),
        quotation_number=quote_number,
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email,
        status=QuotationStatus.PENDING_REVIEW.value,
        subtotal_lkr=Decimal("0.00"),
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=Decimal("0.00"),
        estimated_amount_lkr=Decimal("0.00"),
        final_amount_lkr=None,
        price_revisions=[],
        technical_details=tech_details,
        estimate_notice="Your 3D printing quote request has been received. Our team will review your model and send you the final price.",
        valid_until=valid_until,
        notes=payload.notes,
        created_by_partner=payload.created_by_partner or (current_user.full_name if current_user else "Website Quote Request"),
        created_at=now,
    )
    db.add(quotation)
    await db.flush()

    item = QuotationItem(
        id=str(uuid.uuid4()),
        quotation_id=quotation.id,
        slicing_job_id=job.id,
        title=item_title,
        description=f"Layer Height: {job.layer_height_mm}mm, Material: {job.material_type}, Infill: {job.infill_percentage}%",
        material=job.material_type,
        layer_height_mm=job.layer_height_mm,
        filament_grams=Decimal(str(job.filament_used_grams)),
        estimated_hours=hours,
        quantity=payload.quantity,
        unit_price_lkr=Decimal("0.00"),
        total_price_lkr=Decimal("0.00"),
    )
    db.add(item)
    await db.commit()
    await db.refresh(quotation)

    return _serialize_quotation(quotation, is_staff=is_staff)


@router.post("/orders/from-slice", status_code=status.HTTP_201_CREATED)
async def create_order_from_slice(
    payload: CreateOrderFromSliceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Create a 3D print order from a slicing job.

    For guests and customers, the request starts unpriced (PENDING_REVIEW, 0.00 total, cannot accept payment
    until a founder sets the final price) and no price fields are returned in the response.
    """
    is_staff = _is_staff_user(current_user)
    if not payload.customer_name or not payload.customer_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer name is required.")
    if not payload.customer_email and not payload.customer_phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one contact method (email or phone) is required.")

    job_query = select(SlicingJob).options(selectinload(SlicingJob.cad_model)).where(SlicingJob.id == payload.slicing_job_id)
    job_res = await db.execute(job_query)
    job = job_res.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Slicing job '{payload.slicing_job_id}' not found.",
        )

    assert_not_demo_slicing_job_for_production_queue(job)

    order_number = await get_next_order_number(db)
    now = datetime.now(timezone.utc)

    suggested_unit_price = Decimal(str(job.calculated_price_lkr)).quantize(Decimal("0.01"))
    suggested_total = (suggested_unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))
    hours = (Decimal(str(job.estimated_duration_seconds)) / Decimal("3600.0")).quantize(Decimal("0.01"))
    duration_formatted = _format_duration_compact(job.estimated_duration_seconds)

    item_title = payload.custom_title or f"3D Print: {job.cad_model.original_filename if job.cad_model else 'Model.stl'}"

    tech_details = {
        "is_3d_print_request": True,
        "cad_model_id": job.cad_model_id,
        "cad_filename": job.cad_model.original_filename if job.cad_model else "Model.stl",
        "dimensions_x_mm": str(job.cad_model.bounding_box_x_mm) if job.cad_model else "0",
        "dimensions_y_mm": str(job.cad_model.bounding_box_y_mm) if job.cad_model else "0",
        "dimensions_z_mm": str(job.cad_model.bounding_box_z_mm) if job.cad_model else "0",
        "volume_cm3": str(job.cad_model.mesh_volume_cm3) if job.cad_model else "0",
        "material": job.material_type,
        "layer_height_mm": str(job.layer_height_mm),
        "infill_percentage": job.infill_percentage,
        "quantity": payload.quantity,
        "filament_grams": str(job.filament_used_grams),
        "estimated_duration_seconds": job.estimated_duration_seconds,
        "estimated_duration_formatted": duration_formatted,
        "estimated_hours": str(hours),
        # Internal pricing fields (founders only)
        "rate_per_gram_lkr": str(job.rate_per_gram_lkr),
        "suggested_unit_price_lkr": str(suggested_unit_price),
        "suggested_price_lkr": str(suggested_total),
    }

    unit_price_saved = suggested_unit_price if is_staff else Decimal("0.00")
    total_saved = suggested_total if is_staff else Decimal("0.00")
    initial_status = OrderStatus.QUEUED.value if is_staff else "PENDING_REVIEW"

    order = Order(
        id=str(uuid.uuid4()),
        order_number=order_number,
        order_type="3D_PRINTING",
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email,
        status=initial_status,
        payment_status=PaymentStatus.UNPAID.value,
        paid_amount_lkr=Decimal("0.00"),
        payment_method=None,
        payment_collected_by=None,
        paid_at=None,
        estimated_amount_lkr=total_saved,
        total_amount_lkr=total_saved,
        final_amount_lkr=None,
        price_revisions=[],
        technical_details=tech_details,
        notes=payload.notes,
        assigned_partner="Janitha",
        created_at=now,
    )
    db.add(order)
    await db.flush()

    item = OrderItem(
        id=str(uuid.uuid4()),
        order_id=order.id,
        slicing_job_id=job.id,
        title=item_title,
        description=f"Layer Height: {job.layer_height_mm}mm, Material: {job.material_type}, Infill: {job.infill_percentage}%",
        material=job.material_type,
        layer_height_mm=job.layer_height_mm,
        filament_grams=Decimal(str(job.filament_used_grams)),
        estimated_hours=hours,
        quantity=payload.quantity,
        unit_price_lkr=unit_price_saved,
        total_price_lkr=total_saved,
    )
    db.add(item)
    await db.commit()
    await db.refresh(order)

    return _serialize_order(order, is_staff=is_staff)


@router.get("/my-quotations")
async def list_my_quotations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Retrieve all quotations requested by or addressed to the currently authenticated customer."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.customer_email == current_user.email)
        .order_by(desc(Quotation.created_at))
    )
    result = await db.execute(query)
    is_staff = _is_staff_user(current_user)
    return [_serialize_quotation(q, is_staff=is_staff) for q in result.scalars().all()]


@router.get("/my-orders")
@router.get("/orders/my-orders")
async def list_my_orders(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Retrieve all production orders associated with the currently authenticated customer."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.customer_email == current_user.email)
        .order_by(desc(Order.created_at))
    )
    result = await db.execute(query)
    is_staff = _is_staff_user(current_user)
    return [_serialize_order(o, is_staff=is_staff) for o in result.scalars().all()]


@router.post("/customer-request", status_code=status.HTTP_201_CREATED)
async def submit_customer_request(
    payload: CreateCustomerInquiryRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Submit a custom service quotation inquiry. Open to both guests and registered customers."""
    customer_name = current_user.full_name if current_user else (payload.customer_name or "Guest Customer")
    customer_email = current_user.email if current_user else payload.customer_email
    customer_phone = (payload.customer_phone or current_user.phone) if current_user else payload.customer_phone

    if not customer_email and not customer_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one contact method (email or phone) is required to receive your quotation.",
        )

    quote_number = await get_next_quotation_number(db)
    now = datetime.now(timezone.utc)
    valid_until = now + timedelta(days=14)

    quotation = Quotation(
        id=str(uuid.uuid4()),
        quotation_number=quote_number,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_email=customer_email,
        status=QuotationStatus.PENDING_REVIEW.value,
        subtotal_lkr=Decimal("0.00"),
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=Decimal("0.00"),
        estimated_amount_lkr=Decimal("0.00"),
        final_amount_lkr=None,
        price_revisions=[],
        technical_details={
            "service_type": payload.service_type,
            "title": payload.title,
            "description": payload.description,
            "quantity": payload.quantity,
        },
        estimate_notice="Notice: This quotation is an initial estimate. The final price may change after technical review of 3D geometry, toolpaths, or production requirements.",
        valid_until=valid_until,
        notes=payload.notes,
        created_by_partner="Customer Portal" if current_user else "Guest Checkout",
        created_at=now,
    )
    db.add(quotation)
    await db.flush()

    item = QuotationItem(
        id=str(uuid.uuid4()),
        quotation_id=quotation.id,
        title=f"[{payload.service_type}] {payload.title}",
        description=payload.description or f"Customer quotation request for {payload.service_type}",
        material=payload.service_type,
        layer_height_mm=Decimal("0.20"),
        filament_grams=Decimal("0.00"),
        estimated_hours=Decimal("0.00"),
        quantity=payload.quantity,
        unit_price_lkr=Decimal("0.00"),
        total_price_lkr=Decimal("0.00"),
    )
    db.add(item)
    await db.commit()
    await db.refresh(quotation)
    return _serialize_quotation(quotation, is_staff=_is_staff_user(current_user))


@router.get("/quotations")
async def list_quotations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(25, ge=1, le=100),
):
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
    )
    # Customers only see their own records
    if current_user.role == UserRole.CUSTOMER.value:
        query = query.where(Quotation.customer_email == current_user.email)

    query = query.order_by(desc(Quotation.created_at)).limit(limit)
    result = await db.execute(query)
    is_staff = _is_staff_user(current_user)
    return [_serialize_quotation(q, is_staff=is_staff) for q in result.scalars().all()]


@router.get("/quotations/{quotation_id}")
async def get_quotation_by_id(
    quotation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.id == quotation_id)
    )
    result = await db.execute(query)
    quote = result.scalar_one_or_none()
    if not quote:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found.",
        )
    # Ensure customer cannot view other customers' quotes
    if current_user.role == UserRole.CUSTOMER.value and quote.customer_email != current_user.email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: you do not have permission to view this quotation.",
        )
    return _serialize_quotation(quote, is_staff=_is_staff_user(current_user))


@router.post("/quotations/{quotation_id}/accept-estimate")
async def accept_estimated_quotation(
    quotation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Customer accepts the initial estimated quotation to request production assessment."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.id == quotation_id)
    )
    res = await db.execute(query)
    quote = res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    if current_user.role == UserRole.CUSTOMER.value and quote.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    quote.status = QuotationStatus.ESTIMATE_ACCEPTED.value
    await db.commit()
    await db.refresh(quote)
    return _serialize_quotation(quote, is_staff=_is_staff_user(current_user))


@router.patch("/quotations/{quotation_id}/revise-price", response_model=QuotationResponse)
async def revise_quotation_price(
    quotation_id: str,
    payload: ReviseQuotationPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Business/Founders review the job and determine actual final price."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.id == quotation_id)
    )
    res = await db.execute(query)
    quote = res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    now = datetime.now(timezone.utc)
    prev_amt = quote.final_amount_lkr or quote.estimated_amount_lkr or quote.total_amount_lkr
    rev_entry = {
        "revised_at": now.isoformat(),
        "revised_by": current_user.full_name,
        "amount_lkr": str(payload.final_amount_lkr),
        "new_amount_lkr": str(payload.final_amount_lkr),
        "previous_amount_lkr": str(prev_amt),
        "notes": payload.price_revision_notes,
        "reason": payload.price_revision_notes or "",
    }
    revisions = list(quote.price_revisions or [])
    revisions.append(rev_entry)
    quote.price_revisions = revisions
    quote.approved_by_partner = current_user.full_name

    quote.final_amount_lkr = payload.final_amount_lkr
    quote.subtotal_lkr = payload.final_amount_lkr
    quote.total_amount_lkr = payload.final_amount_lkr
    quote.price_revision_notes = payload.price_revision_notes

    # New unpriced quote request or revised price differing from estimate goes to customer for approval
    if quote.status == QuotationStatus.PENDING_REVIEW.value or (
        quote.estimated_amount_lkr > 0 and quote.final_amount_lkr != quote.estimated_amount_lkr
    ):
        quote.status = QuotationStatus.PRICE_REVISED.value
    elif quote.estimated_amount_lkr == 0:
        quote.status = QuotationStatus.PRICE_REVISED.value
    else:
        quote.status = QuotationStatus.CONFIRMED.value

    await db.commit()
    await db.refresh(quote)
    return quote


@router.post("/quotations/{quotation_id}/customer-confirm-revision")
async def customer_confirm_revised_price(
    quotation_id: str,
    payload: ConfirmPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Customer approves the revised final price before proceeding to invoicing."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.id == quotation_id)
    )
    res = await db.execute(query)
    quote = res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    if current_user and current_user.role == UserRole.CUSTOMER.value and quote.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    quote.status = QuotationStatus.CONFIRMED.value
    if payload.notes:
        quote.notes = f"{quote.notes or ''}\n[Customer Confirmed]: {payload.notes}".strip()

    await db.commit()
    await db.refresh(quote)
    return _serialize_quotation(quote, is_staff=_is_staff_user(current_user))


@router.post("/quotations/{quotation_id}/customer-reject-revision")
async def customer_reject_revised_price(
    quotation_id: str,
    payload: ConfirmPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Customer rejects the revised final price."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice))
        .where(Quotation.id == quotation_id)
    )
    res = await db.execute(query)
    quote = res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    if current_user and current_user.role == UserRole.CUSTOMER.value and quote.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    quote.status = QuotationStatus.REJECTED.value
    if payload.notes:
        quote.notes = f"{quote.notes or ''}\n[Customer Rejected]: {payload.notes}".strip()

    await db.commit()
    await db.refresh(quote)
    return _serialize_quotation(quote, is_staff=_is_staff_user(current_user))


DISCOUNT_THRESHOLD_LKR = Decimal("10000.00")


def _resolve_invoice_discount(subtotal: Decimal, requested_discount: Decimal) -> tuple[Decimal, Decimal]:
    """Validate and apply an invoice discount (allowed only for orders strictly above Rs. 10,000)."""
    discount = Decimal(str(requested_discount or 0)).quantize(Decimal("0.01"))
    sub = Decimal(str(subtotal)).quantize(Decimal("0.01"))
    if discount < Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Discount cannot be negative.",
        )
    if discount > Decimal("0.00") and sub <= DISCOUNT_THRESHOLD_LKR:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Discounts can only be issued for orders above Rs. 10,000.00.",
        )
    if discount >= sub:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Discount must be less than the order total.",
        )
    return discount, (sub - discount).quantize(Decimal("0.01"))


@router.post("/quotations/{quotation_id}/generate-invoice", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def generate_final_invoice(
    quotation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
    payload: GenerateInvoiceRequest = GenerateInvoiceRequest(),
):
    """Once the final price is agreed upon, the business issues the official final invoice."""
    query = (
        select(Quotation)
        .options(selectinload(Quotation.items), selectinload(Quotation.invoice), selectinload(Quotation.order))
        .where(Quotation.id == quotation_id)
    )
    res = await db.execute(query)
    quote = res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    # Prevent duplicate invoices
    if quote.invoice:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An invoice has already been issued for this quotation.",
        )

    now = datetime.now(timezone.utc)
    due_date = now + timedelta(days=payload.due_days)
    # Keep a single unified reference number across Quote, Order, and Invoice
    shared_ref = quote.order.order_number if quote.order else quote.quotation_number
    invoice_number = await _resolve_unique_ref(db, Invoice, Invoice.invoice_number, shared_ref)
    final_amount = quote.final_amount_lkr or quote.total_amount_lkr
    if not final_amount or final_amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot issue an official invoice before a final price has been set.",
        )

    discount_lkr, grand_total_lkr = _resolve_invoice_discount(final_amount, payload.discount_lkr)

    invoice = Invoice(
        id=str(uuid.uuid4()),
        invoice_number=invoice_number,
        quotation_id=quote.id,
        order_id=quote.order.id if quote.order else None,
        customer_name=quote.customer_name,
        customer_phone=quote.customer_phone,
        customer_email=quote.customer_email,
        subtotal_lkr=final_amount,
        discount_lkr=discount_lkr,
        total_amount_lkr=grand_total_lkr,
        status=InvoiceStatus.ISSUED.value,
        issue_date=now,
        due_date=due_date,
        notes=payload.notes or quote.notes,
        created_by_partner=current_user.full_name,
        created_at=now,
    )
    db.add(invoice)
    await db.flush()

    quote.status = QuotationStatus.INVOICED.value
    quote.discount_lkr = discount_lkr
    quote.total_amount_lkr = grand_total_lkr
    quote.final_amount_lkr = grand_total_lkr

    if quote.order:
        quote.order.invoice_id = invoice.id
        quote.order.total_amount_lkr = grand_total_lkr
        quote.order.final_amount_lkr = grand_total_lkr
        invoice.order_id = quote.order.id
    else:
        # Automatically queue a production Order when invoicing a Quote that has no Order yet
        td = quote.technical_details or {}
        is_pcb = bool(td.get("is_pcb_request")) or (
            any("pcb" in (it.material or "").lower() or "pcb" in (it.title or "").lower() for it in (quote.items or []))
        )
        order_type = "PCB_PRINTING" if is_pcb else "3D_PRINTING"
        order_number = await _resolve_unique_ref(db, Order, Order.order_number, shared_ref)
        new_order = Order(
            id=str(uuid.uuid4()),
            order_number=order_number,
            quotation_id=quote.id,
            client_id=quote.client_id,
            customer_name=quote.customer_name,
            customer_phone=quote.customer_phone,
            customer_email=quote.customer_email,
            order_type=order_type,
            status=OrderStatus.QUEUED.value,
            payment_status=PaymentStatus.UNPAID.value,
            paid_amount_lkr=Decimal("0.00"),
            total_amount_lkr=grand_total_lkr,
            estimated_amount_lkr=quote.estimated_amount_lkr or final_amount,
            final_amount_lkr=grand_total_lkr,
            price_revision_notes=quote.price_revision_notes,
            price_revisions=list(quote.price_revisions or []),
            technical_details=dict(td),
            approved_by_partner=current_user.full_name,
            invoice_id=invoice.id,
            notes=payload.notes or quote.notes,
            assigned_partner=current_user.full_name,
            created_at=now,
        )
        db.add(new_order)
        await db.flush()

        for q_item in quote.items or []:
            db.add(
                OrderItem(
                    id=str(uuid.uuid4()),
                    order_id=new_order.id,
                    slicing_job_id=q_item.slicing_job_id,
                    title=q_item.title,
                    description=q_item.description,
                    material=q_item.material,
                    layer_height_mm=q_item.layer_height_mm,
                    filament_grams=q_item.filament_grams,
                    estimated_hours=q_item.estimated_hours,
                    quantity=q_item.quantity,
                    unit_price_lkr=q_item.unit_price_lkr,
                    total_price_lkr=q_item.total_price_lkr,
                )
            )
        invoice.order_id = new_order.id

    await db.commit()
    await db.refresh(invoice)
    return invoice


@router.get("/invoices", response_model=List[InvoiceResponse])
async def list_invoices(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
    limit: int = Query(50, ge=1, le=100),
):
    """List all official invoices (Founders only)."""
    query = select(Invoice).order_by(desc(Invoice.created_at)).limit(limit)
    res = await db.execute(query)
    return res.scalars().all()


@router.get("/my-invoices")
async def list_my_invoices(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Customer retrieves all official invoices issued to them (internal discounts hidden)."""
    query = (
        select(Invoice)
        .where(Invoice.customer_email == current_user.email)
        .order_by(desc(Invoice.created_at))
    )
    res = await db.execute(query)
    is_staff = _is_staff_user(current_user)
    return [_serialize_invoice(inv, is_staff=is_staff) for inv in res.scalars().all()]


@router.get("/invoices/{invoice_id}")
async def get_invoice_by_id(
    invoice_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Get single official invoice by ID (internal discounts hidden from customers)."""
    query = select(Invoice).where(Invoice.id == invoice_id)
    res = await db.execute(query)
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    if current_user.role == UserRole.CUSTOMER.value and inv.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    return _serialize_invoice(inv, is_staff=_is_staff_user(current_user))


@router.get("/orders")
async def list_orders(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(50, ge=1, le=100),
):
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
    )
    # Customers only see their own orders
    if current_user.role == UserRole.CUSTOMER.value:
        query = query.where(Order.customer_email == current_user.email)

    query = query.order_by(desc(Order.created_at)).limit(limit)
    result = await db.execute(query)
    is_staff = _is_staff_user(current_user)
    return [_serialize_order(o, is_staff=is_staff) for o in result.scalars().all()]


@router.get("/orders/{order_id}")
async def get_order_by_id(
    order_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Retrieve full technical specifications and commercial details of a production order."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if current_user.role == UserRole.CUSTOMER.value and order.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    return _serialize_order(order, is_staff=_is_staff_user(current_user))


@router.patch("/orders/{order_id}/revise-price", response_model=OrderResponse)
async def revise_order_price(
    order_id: str,
    payload: ReviseQuotationPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Authorized founder reviews production details and determines revised final price for an order."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    now = datetime.now(timezone.utc)
    prev_amt = order.final_amount_lkr or order.estimated_amount_lkr or order.total_amount_lkr
    rev_entry = {
        "revised_at": now.isoformat(),
        "revised_by": current_user.full_name,
        "amount_lkr": str(payload.final_amount_lkr),
        "new_amount_lkr": str(payload.final_amount_lkr),
        "previous_amount_lkr": str(prev_amt),
        "notes": payload.price_revision_notes,
        "reason": payload.price_revision_notes or "",
    }
    revisions = list(order.price_revisions or [])
    revisions.append(rev_entry)
    order.price_revisions = revisions
    order.approved_by_partner = current_user.full_name

    order.final_amount_lkr = payload.final_amount_lkr
    order.total_amount_lkr = payload.final_amount_lkr
    order.price_revision_notes = payload.price_revision_notes

    if order.status == "PENDING_REVIEW" or (
        order.estimated_amount_lkr > 0 and order.final_amount_lkr != order.estimated_amount_lkr
    ) or order.estimated_amount_lkr == 0:
        order.status = "PRICE_REVISED"
    else:
        order.status = OrderStatus.QUEUED.value

    await db.commit()
    await db.refresh(order)
    return order


@router.post("/orders/{order_id}/customer-confirm-revision")
async def customer_confirm_order_revision(
    order_id: str,
    payload: ConfirmPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Customer approves revised order amount."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if current_user and current_user.role == UserRole.CUSTOMER.value and order.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    order.status = OrderStatus.QUEUED.value
    if payload.notes:
        order.notes = f"{order.notes or ''}\n[Customer Approved]: {payload.notes}".strip()

    await db.commit()
    await db.refresh(order)
    return _serialize_order(order, is_staff=_is_staff_user(current_user))


@router.post("/orders/{order_id}/customer-reject-revision")
async def customer_reject_order_revision(
    order_id: str,
    payload: ConfirmPriceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Customer rejects revised order amount."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if current_user and current_user.role == UserRole.CUSTOMER.value and order.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    order.status = OrderStatus.CANCELLED.value
    if payload.notes:
        order.notes = f"{order.notes or ''}\n[Customer Rejected]: {payload.notes}".strip()

    await db.commit()
    await db.refresh(order)
    return _serialize_order(order, is_staff=_is_staff_user(current_user))


@router.post("/orders/{order_id}/generate-invoice", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def generate_order_invoice(
    order_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
    payload: GenerateInvoiceRequest = GenerateInvoiceRequest(),
):
    """Generate final invoice for an order once price is confirmed."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.invoice or order.invoice_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An invoice has already been issued for this order.")

    now = datetime.now(timezone.utc)
    due_date = now + timedelta(days=payload.due_days)
    # Reuse the order's number for the invoice
    invoice_number = await _resolve_unique_ref(db, Invoice, Invoice.invoice_number, order.order_number)
    final_amount = order.final_amount_lkr or order.total_amount_lkr
    if not final_amount or final_amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot issue an official invoice before a final price has been set.",
        )

    discount_lkr, grand_total_lkr = _resolve_invoice_discount(final_amount, payload.discount_lkr)

    invoice = Invoice(
        id=str(uuid.uuid4()),
        invoice_number=invoice_number,
        quotation_id=None,
        order_id=order.id,
        customer_name=order.customer_name,
        customer_phone=order.customer_phone,
        customer_email=order.customer_email,
        subtotal_lkr=final_amount,
        discount_lkr=discount_lkr,
        total_amount_lkr=grand_total_lkr,
        status=InvoiceStatus.ISSUED.value,
        issue_date=now,
        due_date=due_date,
        notes=payload.notes or order.notes,
        created_by_partner=current_user.full_name,
        created_at=now,
    )
    db.add(invoice)
    await db.flush()

    order.invoice_id = invoice.id
    order.total_amount_lkr = grand_total_lkr
    order.final_amount_lkr = grand_total_lkr
    await db.commit()
    await db.refresh(invoice)
    return invoice


@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: str,
    payload: UpdateOrderStatusRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Update order manufacturing status (QUEUED, IN_PROGRESS, COMPLETED, DELIVERED, CANCELLED)."""
    valid_statuses = [s.value for s in OrderStatus]
    if payload.status not in valid_statuses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{payload.status}'. Allowed: {valid_statuses}",
        )

    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    # Workflow rule: Do not allow an order to be marked as delivered before the required production stage is completed,
    # unless an authorized founder explicitly overrides the workflow.
    if payload.status == OrderStatus.DELIVERED.value:
        if order.status != OrderStatus.COMPLETED.value and not payload.override_workflow:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot mark order as DELIVERED before required production stage (Done Printing / Done Milling) is completed. Explicit founder override required.",
            )

    order.status = payload.status
    await db.commit()
    await db.refresh(order)
    return order


def _payment_fingerprint(
    order_id: str,
    amount: Decimal,
    collector_founder_id: str,
    payment_method: str,
    received_on_str: str,
) -> str:
    raw = f"{order_id}|{amount.quantize(Decimal('0.01'))}|{collector_founder_id}|{payment_method.strip()}|{received_on_str}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _recompute_order_and_invoice_payment_state(db: AsyncSession, order: Order) -> None:
    """Derive order and linked invoice payment status strictly from non-voided receipts."""
    receipts = list(
        (
            await db.execute(
                select(CustomerPaymentReceipt)
                .options(selectinload(CustomerPaymentReceipt.founder))
                .where(
                    CustomerPaymentReceipt.order_id == order.id,
                    CustomerPaymentReceipt.voided_at.is_(None),
                )
                .order_by(desc(CustomerPaymentReceipt.payment_date), desc(CustomerPaymentReceipt.created_at))
            )
        )
        .scalars()
        .all()
    )
    total_paid = sum((r.amount for r in receipts), Decimal("0.00")).quantize(Decimal("0.01"))
    order.paid_amount_lkr = total_paid

    if total_paid <= Decimal("0.00") or order.total_amount_lkr <= Decimal("0.00"):
        order.payment_status = PaymentStatus.UNPAID.value
        order.payment_collected_by = None
        order.payment_method = None
        order.paid_at = None
    elif total_paid >= order.total_amount_lkr:
        latest = receipts[0]
        order.payment_status = PaymentStatus.PAID.value
        order.payment_collected_by = latest.founder.display_name if latest.founder else None
        order.payment_method = latest.payment_method
        order.paid_at = latest.payment_date
    else:
        latest = receipts[0]
        order.payment_status = PaymentStatus.PARTIALLY_PAID.value
        order.payment_collected_by = latest.founder.display_name if latest.founder else None
        order.payment_method = latest.payment_method
        order.paid_at = latest.payment_date

    linked_invoice = order.invoice or (
        order.quotation.invoice if order.quotation and order.quotation.invoice else None
    )
    if linked_invoice and linked_invoice.status != InvoiceStatus.CANCELLED.value:
        linked_invoice.status = (
            InvoiceStatus.PAID.value
            if total_paid >= order.total_amount_lkr
            else InvoiceStatus.ISSUED.value
        )


@router.get("/orders/{order_id}/payments", response_model=List[PaymentReceiptResponse])
async def list_order_payments(
    order_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """List all payment receipts (including voided) for an order."""
    rows = (
        await db.execute(
            select(CustomerPaymentReceipt)
            .options(selectinload(CustomerPaymentReceipt.founder))
            .where(CustomerPaymentReceipt.order_id == order_id)
            .order_by(desc(CustomerPaymentReceipt.created_at))
        )
    ).scalars().all()
    return [
        PaymentReceiptResponse(
            id=r.id,
            receipt_number=r.receipt_number,
            order_id=r.order_id,
            invoice_id=r.invoice_id,
            collected_by_founder_id=r.collected_by_founder_id,
            collected_by_name=r.founder.display_name if r.founder else None,
            amount=r.amount,
            payment_method=r.payment_method,
            payment_date=r.payment_date,
            idempotency_key=r.idempotency_key,
            voided_at=r.voided_at,
            void_reason=r.void_reason,
            notes=r.notes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/orders/{order_id}/payment", response_model=OrderResponse)
@router.post("/orders/{order_id}/record-payment", response_model=OrderResponse)
async def record_order_payment(
    order_id: str,
    payload: RecordPaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Record a customer payment atomically with receipt + INCOME SharedEvent + JE.

    Order and invoice status are always derived from non-voided receipts.
    No silent fallback to a default founder; unknown/missing collector returns 422.
    """
    if payload.payment_status and payload.payment_status.upper() == PaymentStatus.UNPAID.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resetting an order to UNPAID is disabled. Void individual payment receipts instead.",
        )

    # Strict collector resolution (no silent fallback)
    founder: Optional[Founder] = None
    if payload.collected_by_founder_id:
        founder = (
            await db.execute(select(Founder).where(Founder.id == payload.collected_by_founder_id))
        ).scalar_one_or_none()
        if not founder:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="collected_by_founder_id does not match an existing founder.",
            )
    elif payload.payment_collected_by:
        founder = (
            await db.execute(select(Founder).where(Founder.display_name == payload.payment_collected_by))
        ).scalar_one_or_none()
        if not founder:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown collector '{payload.payment_collected_by}'. Provide a valid collected_by_founder_id.",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="collected_by_founder_id is required.",
        )

    raw_amount = payload.amount if payload.amount is not None else payload.paid_amount_lkr
    if raw_amount is None or raw_amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A positive payment amount is required.",
        )
    payment_amount = raw_amount.quantize(Decimal("0.01"))
    received_on = payload.received_on or today_colombo()
    payment_method = (payload.payment_method or "Cash").strip()
    fingerprint = _payment_fingerprint(order_id, payment_amount, founder.id, payment_method, received_on.isoformat())

    # Pre-check idempotency key before acquiring order lock
    if payload.idempotency_key:
        existing_rcpt = (
            await db.execute(
                select(CustomerPaymentReceipt).where(
                    CustomerPaymentReceipt.idempotency_key == payload.idempotency_key
                )
            )
        ).scalar_one_or_none()
        if existing_rcpt:
            if existing_rcpt.request_fingerprint != fingerprint:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used with a different payment request.",
                )
            existing_order = (
                await db.execute(
                    select(Order)
                    .options(selectinload(Order.items), selectinload(Order.invoice))
                    .where(Order.id == order_id)
                )
            ).scalar_one_or_none()
            if existing_order:
                return existing_order

    # Lock order row to serialize concurrent payments (API-19)
    order_stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.invoice),
            selectinload(Order.quotation).selectinload(Quotation.invoice),
        )
        .where(Order.id == order_id)
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        order_stmt = order_stmt.with_for_update()
    order = (await db.execute(order_stmt)).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.total_amount_lkr <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot record payment for a request with no final price set.",
        )

    # Derive live paid total from non-voided receipts under lock
    already_paid = (
        await db.execute(
            select(func.coalesce(func.sum(CustomerPaymentReceipt.amount), Decimal("0.00"))).where(
                CustomerPaymentReceipt.order_id == order.id,
                CustomerPaymentReceipt.voided_at.is_(None),
            )
        )
    ).scalar_one()
    already_paid = Decimal(str(already_paid)).quantize(Decimal("0.01"))
    remaining = (order.total_amount_lkr - already_paid).quantize(Decimal("0.01"))

    if remaining <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order is already fully paid. Duplicate payment recording prevented.",
        )

    if payment_amount > remaining:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment amount ({payment_amount}) exceeds remaining balance ({remaining}).",
        )

    rev_code = revenue_account_code_for_order_type(order.order_type)
    rev_acc = (await db.execute(select(Account).where(Account.code == rev_code))).scalar_one_or_none()
    if not rev_acc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Revenue account '{rev_code}' is missing from Chart of Accounts.",
        )

    now = datetime.now(timezone.utc)
    rcpt_num = f"RCPT-{received_on.year}-{uuid.uuid4().hex[:8].upper()}"
    invoice_id = order.invoice_id or (
        order.quotation.invoice.id if order.quotation and order.quotation.invoice else None
    )

    receipt = CustomerPaymentReceipt(
        id=str(uuid.uuid4()),
        receipt_number=rcpt_num,
        order_id=order.id,
        invoice_id=invoice_id,
        collected_by_founder_id=founder.id,
        amount=payment_amount,
        payment_method=payment_method,
        payment_date=now,
        idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
        notes=payload.notes or f"Payment collected by {founder.display_name} for order {order.order_number}",
        recorded_by_id=current_user.id,
        created_at=now,
    )
    db.add(receipt)

    try:
        await db.flush()
        await post_shared_event(
            db,
            kind=SharedEventKind.INCOME.value,
            amount=payment_amount,
            actor_founder_id=founder.id,
            ledger_account_id=rev_acc.id,
            source_type="PAYMENT_RECEIPT",
            source_id=receipt.id,
            description=f"Payment {rcpt_num} for order {order.order_number} ({order.order_type})",
            occurred_on=received_on,
            created_by=current_user.id,
            source_document=rcpt_num,
        )
        await _recompute_order_and_invoice_payment_state(db, order)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if payload.idempotency_key:
            dup = (
                await db.execute(
                    select(CustomerPaymentReceipt).where(
                        CustomerPaymentReceipt.idempotency_key == payload.idempotency_key
                    )
                )
            ).scalar_one_or_none()
            if dup and dup.request_fingerprint == fingerprint:
                reloaded = (
                    await db.execute(
                        select(Order)
                        .options(selectinload(Order.items), selectinload(Order.invoice))
                        .where(Order.id == order_id)
                    )
                ).scalar_one()
                return reloaded
            if dup:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used with a different payment request.",
                )
        raise

    await db.refresh(order)
    return order


@router.post("/payments/{receipt_id}/void", response_model=OrderResponse)
async def void_payment_receipt(
    receipt_id: str,
    payload: VoidPaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Void a customer payment receipt, post a reversal INCOME event + JE, and recompute order/invoice."""
    rcpt_stmt = select(CustomerPaymentReceipt).where(CustomerPaymentReceipt.id == receipt_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        rcpt_stmt = rcpt_stmt.with_for_update()
    receipt = (await db.execute(rcpt_stmt)).scalar_one_or_none()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment receipt not found.")

    if receipt.voided_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment receipt is already voided.")

    order_stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.invoice),
            selectinload(Order.quotation).selectinload(Quotation.invoice),
        )
        .where(Order.id == receipt.order_id)
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        order_stmt = order_stmt.with_for_update()
    order = (await db.execute(order_stmt)).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked order not found.")

    event = (
        await db.execute(
            select(SharedEvent).where(
                SharedEvent.source_type == "PAYMENT_RECEIPT",
                SharedEvent.source_id == receipt.id,
                SharedEvent.reversal_of_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No posted shared event found for this payment receipt.",
        )

    await reverse_shared_event(
        db,
        original_event_id=event.id,
        reason=payload.reason,
        reversed_by=current_user.id,
    )

    receipt.voided_at = datetime.now(timezone.utc)
    receipt.voided_by = current_user.id
    receipt.void_reason = payload.reason.strip()
    await db.flush()

    await _recompute_order_and_invoice_payment_state(db, order)
    await db.commit()
    await db.refresh(order)
    return order


async def _user_names_for_receipts(db: AsyncSession, receipts: List[CustomerPaymentReceipt]) -> dict[str, str]:
    ids = {uid for r in receipts for uid in (r.recorded_by_id, r.voided_by) if uid}
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()
    return {uid: name for uid, name in rows}


def _to_receipt_response(r: CustomerPaymentReceipt, user_names: dict[str, str]) -> PaymentReceiptResponse:
    return PaymentReceiptResponse(
        id=r.id,
        receipt_number=r.receipt_number,
        order_id=r.order_id,
        invoice_id=r.invoice_id,
        collected_by_founder_id=r.collected_by_founder_id,
        collected_by_name=r.founder.display_name if r.founder else None,
        recorded_by_id=r.recorded_by_id,
        recorded_by_name=user_names.get(r.recorded_by_id) if r.recorded_by_id else None,
        amount=r.amount,
        payment_method=r.payment_method,
        payment_date=r.payment_date,
        idempotency_key=r.idempotency_key,
        voided_at=r.voided_at,
        voided_by_id=r.voided_by,
        voided_by_name=user_names.get(r.voided_by) if r.voided_by else None,
        void_reason=r.void_reason,
        notes=r.notes,
        created_at=r.created_at,
    )


@router.get("/payments", response_model=List[PaymentReceiptResponse])
async def list_all_payments(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """List all customer payment receipts (order-linked and direct)."""
    rows = list(
        (
            await db.execute(
                select(CustomerPaymentReceipt)
                .options(selectinload(CustomerPaymentReceipt.founder))
                .order_by(desc(CustomerPaymentReceipt.created_at))
            )
        )
        .scalars()
        .all()
    )
    user_names = await _user_names_for_receipts(db, rows)
    return [_to_receipt_response(r, user_names) for r in rows]


@router.post("/payments/direct", response_model=PaymentReceiptResponse, status_code=status.HTTP_201_CREATED)
async def record_direct_payment(
    payload: DirectPaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Record a customer payment without an order.

    Atomically creates a CustomerPaymentReceipt (order_id=None) and posts an INCOME
    SharedEvent + JE to the revenue account matching service_type. Prevents duplicates
    via idempotency_key + request_fingerprint.
    """
    founder = (
        await db.execute(select(Founder).where(Founder.id == payload.collected_by_founder_id))
    ).scalar_one_or_none()
    if not founder:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="collected_by_founder_id does not match an existing founder.",
        )

    payment_amount = payload.amount.quantize(Decimal("0.01"))
    received_on = payload.received_on or today_colombo()
    payment_method = (payload.payment_method or "Cash").strip()
    service_type = (payload.service_type or "MIXED").strip().upper()
    customer_name = payload.customer_name.strip()
    desc_text = payload.description.strip()

    fp_raw = (
        f"DIRECT|{customer_name}|{desc_text}|{service_type}|{payment_amount}|"
        f"{founder.id}|{payment_method}|{received_on.isoformat()}"
    )
    fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()

    if payload.idempotency_key:
        existing = (
            await db.execute(
                select(CustomerPaymentReceipt)
                .options(selectinload(CustomerPaymentReceipt.founder))
                .where(CustomerPaymentReceipt.idempotency_key == payload.idempotency_key)
            )
        ).scalar_one_or_none()
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used with a different payment request.",
                )
            names = await _user_names_for_receipts(db, [existing])
            return _to_receipt_response(existing, names)

    rev_code = revenue_account_code_for_order_type(service_type)
    rev_acc = (await db.execute(select(Account).where(Account.code == rev_code))).scalar_one_or_none()
    if not rev_acc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Revenue account '{rev_code}' is missing from Chart of Accounts.",
        )

    now = datetime.now(timezone.utc)
    rcpt_num = f"RCPT-{received_on.year}-{uuid.uuid4().hex[:8].upper()}"
    receipt = CustomerPaymentReceipt(
        id=str(uuid.uuid4()),
        receipt_number=rcpt_num,
        order_id=None,
        invoice_id=None,
        collected_by_founder_id=founder.id,
        amount=payment_amount,
        payment_method=payment_method,
        payment_date=now,
        idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
        notes=f"{customer_name} — {desc_text} ({service_type})",
        recorded_by_id=current_user.id,
        created_at=now,
    )
    db.add(receipt)

    try:
        await db.flush()
        await post_shared_event(
            db,
            kind=SharedEventKind.INCOME.value,
            amount=payment_amount,
            actor_founder_id=founder.id,
            ledger_account_id=rev_acc.id,
            source_type="PAYMENT_RECEIPT",
            source_id=receipt.id,
            description=f"Direct payment {rcpt_num} from {customer_name}: {desc_text} ({service_type})",
            occurred_on=received_on,
            created_by=current_user.id,
            source_document=rcpt_num,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if payload.idempotency_key:
            dup = (
                await db.execute(
                    select(CustomerPaymentReceipt)
                    .options(selectinload(CustomerPaymentReceipt.founder))
                    .where(CustomerPaymentReceipt.idempotency_key == payload.idempotency_key)
                )
            ).scalar_one_or_none()
            if dup and dup.request_fingerprint == fingerprint:
                names = await _user_names_for_receipts(db, [dup])
                return _to_receipt_response(dup, names)
            if dup:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used with a different payment request.",
                )
        raise

    loaded = (
        await db.execute(
            select(CustomerPaymentReceipt)
            .options(selectinload(CustomerPaymentReceipt.founder))
            .where(CustomerPaymentReceipt.id == receipt.id)
        )
    ).scalar_one()
    names = await _user_names_for_receipts(db, [loaded])
    return _to_receipt_response(loaded, names)


@router.post("/payments/direct/{receipt_id}/void", response_model=PaymentReceiptResponse)
async def void_direct_payment_receipt(
    receipt_id: str,
    payload: VoidPaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Void a standalone (orderless) customer payment receipt by posting a reversal INCOME event."""
    rcpt_stmt = (
        select(CustomerPaymentReceipt)
        .options(selectinload(CustomerPaymentReceipt.founder))
        .where(CustomerPaymentReceipt.id == receipt_id)
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        rcpt_stmt = rcpt_stmt.with_for_update()
    receipt = (await db.execute(rcpt_stmt)).scalar_one_or_none()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment receipt not found.")
    if receipt.order_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Receipt is linked to an order. Use /payments/{receipt_id}/void instead.",
        )
    if receipt.voided_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment receipt is already voided.")

    event = (
        await db.execute(
            select(SharedEvent).where(
                SharedEvent.source_type == "PAYMENT_RECEIPT",
                SharedEvent.source_id == receipt.id,
                SharedEvent.reversal_of_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No posted shared event found for this payment receipt.",
        )

    await reverse_shared_event(
        db,
        original_event_id=event.id,
        reason=payload.reason,
        reversed_by=current_user.id,
    )

    receipt.voided_at = datetime.now(timezone.utc)
    receipt.voided_by = current_user.id
    receipt.void_reason = payload.reason
    await db.commit()
    await db.refresh(receipt)

    names = await _user_names_for_receipts(db, [receipt])
    return _to_receipt_response(receipt, names)


@router.get("/notifications")
async def list_founder_notifications(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
    limit: int = Query(20, ge=1, le=50),
):
    """Recent customer quote requests and orders for founder notification bell."""
    q_res = await db.execute(
        select(Quotation)
        .options(selectinload(Quotation.items))
        .order_by(desc(Quotation.created_at))
        .limit(15)
    )
    o_res = await db.execute(
        select(Order)
        .options(selectinload(Order.items))
        .order_by(desc(Order.created_at))
        .limit(15)
    )

    items: list[dict] = []

    for q in q_res.scalars().all():
        td = q.technical_details or {}
        is_pcb = bool(td.get("is_pcb_request")) or any(
            "pcb" in (it.material or "").lower() or "pcb" in (it.title or "").lower()
            for it in (q.items or [])
        )
        svc = "PCB Printing" if is_pcb else "3D Printing"
        first_item = q.items[0].title if q.items else svc
        items.append(
            {
                "id": f"quote-{q.id}",
                "kind": "QUOTE_REQUEST",
                "reference": q.quotation_number,
                "customer_name": q.customer_name,
                "title": f"Quote request ({svc})",
                "detail": first_item,
                "status": q.status,
                "created_at": q.created_at.isoformat() if q.created_at else "",
                "href": "/orders",
            }
        )

    for o in o_res.scalars().all():
        svc = "PCB Printing" if o.order_type == "PCB_PRINTING" else "3D Printing"
        first_item = o.items[0].title if o.items else svc
        items.append(
            {
                "id": f"order-{o.id}",
                "kind": "ORDER",
                "reference": o.order_number,
                "customer_name": o.customer_name,
                "title": f"Order ({svc})",
                "detail": first_item,
                "status": o.status,
                "created_at": o.created_at.isoformat() if o.created_at else "",
                "href": "/orders",
            }
        )

    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"items": items[:limit]}


# ==============================================================================
# Gmail SMTP Email Delivery (Quotations & Invoices)
# ==============================================================================

_MAX_PDF_ATTACHMENT_BYTES = 15 * 1024 * 1024  # 15 MB


def get_email_service() -> EmailService:
    """Dependency factory for EmailService (overrideable in tests)."""
    return EmailService()


async def _validate_pdf_upload(pdf_file: Optional[UploadFile]) -> bytes:
    """Validate that an uploaded PDF attachment is present, non-empty, and a valid PDF."""
    if pdf_file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF attachment is required. Please wait for the PDF to finish preparing and try again.",
        )
    content = await pdf_file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The attached PDF file is empty.",
        )
    if len(content) > _MAX_PDF_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF attachment exceeds the 15 MB limit.",
        )
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid attachment format. Only valid PDF files are accepted.",
        )
    return content


@router.get(
    "/email-status",
    response_model=EmailStatusResponse,
    tags=["Commercial: Email Delivery"],
)
async def get_email_status(
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER))],
    email_service: Annotated[EmailService, Depends(get_email_service)],
):
    """Return non-sensitive SMTP configuration status for administrators."""
    return EmailStatusResponse(
        configured=email_service.is_configured,
        host=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        from_name=settings.SMTP_FROM_NAME,
        has_username=bool(settings.SMTP_USERNAME and settings.SMTP_USERNAME.strip()),
    )


@router.get(
    "/quotations/{quotation_id}/email-logs",
    response_model=List[EmailLogResponse],
    tags=["Commercial: Email Delivery"],
)
async def list_quotation_email_logs(
    quotation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER))],
):
    """Retrieve email delivery history for a specific quotation."""
    q_res = await db.execute(select(Quotation).where(Quotation.id == quotation_id))
    if not q_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Quotation not found.")

    res = await db.execute(
        select(EmailLog)
        .where(
            EmailLog.quotation_id == quotation_id,
            EmailLog.email_type == EmailType.QUOTATION.value,
        )
        .order_by(desc(EmailLog.created_at))
    )
    return [EmailLogResponse.model_validate(log) for log in res.scalars().all()]


@router.get(
    "/invoices/{invoice_id}/email-logs",
    response_model=List[EmailLogResponse],
    tags=["Commercial: Email Delivery"],
)
async def list_invoice_email_logs(
    invoice_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER))],
):
    """Retrieve email delivery history for a specific invoice."""
    inv_res = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    if not inv_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Invoice not found.")

    res = await db.execute(
        select(EmailLog)
        .where(
            EmailLog.invoice_id == invoice_id,
            EmailLog.email_type == EmailType.INVOICE.value,
        )
        .order_by(desc(EmailLog.created_at))
    )
    return [EmailLogResponse.model_validate(log) for log in res.scalars().all()]


@router.post(
    "/quotations/{quotation_id}/send-email",
    response_model=EmailSendResponse,
    tags=["Commercial: Email Delivery"],
)
async def send_quotation_email_endpoint(
    quotation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER))],
    email_service: Annotated[EmailService, Depends(get_email_service)],
    recipient_email: str = Form(...),
    pdf_file: Optional[UploadFile] = File(None),
    force_resend: bool = Form(False),
):
    """Send an official quotation PDF email to a customer (founders/admins only)."""
    q_res = await db.execute(select(Quotation).where(Quotation.id == quotation_id))
    quote = q_res.scalar_one_or_none()
    if not quote:
        raise HTTPException(status_code=404, detail="Quotation not found.")

    try:
        validated_to = validate_email_address(recipient_email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    pdf_bytes = await _validate_pdf_upload(pdf_file)

    # Duplicate-send safeguard unless admin explicitly confirms resend
    if not force_resend:
        existing_res = await db.execute(
            select(EmailLog).where(
                EmailLog.quotation_id == quote.id,
                EmailLog.email_type == EmailType.QUOTATION.value,
                EmailLog.status == EmailDeliveryStatus.SENT.value,
            )
            .order_by(desc(EmailLog.created_at))
            .limit(1)
        )
        if existing_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This quotation has already been emailed. Confirm resend to send it again.",
            )

    subject = f"Vision Craft | Quotation #{quote.quotation_number} (Do Not Reply)"
    total_val = quote.final_amount_lkr if quote.final_amount_lkr is not None else quote.total_amount_lkr
    valid_until_str = quote.valid_until.strftime("%Y-%m-%d") if quote.valid_until else None

    try:
        validated_to, subject = await email_service.send_quotation_email(
            recipient_email=validated_to,
            customer_name=quote.customer_name,
            quotation_number=quote.quotation_number,
            pdf_bytes=pdf_bytes,
            total_amount_lkr=Decimal(str(total_val)) if total_val is not None else None,
            valid_until_str=valid_until_str,
        )
    except EmailConfigurationError as exc:
        log = EmailLog(
            email_type=EmailType.QUOTATION.value,
            quotation_id=quote.id,
            document_number=quote.quotation_number,
            recipient_email=validated_to,
            subject=subject,
            status=EmailDeliveryStatus.FAILED.value,
            error_message=str(exc),
            sent_by_user_id=current_user.id,
            sent_by_name=current_user.full_name,
        )
        db.add(log)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except EmailDeliveryError as exc:
        log = EmailLog(
            email_type=EmailType.QUOTATION.value,
            quotation_id=quote.id,
            document_number=quote.quotation_number,
            recipient_email=validated_to,
            subject=subject,
            status=EmailDeliveryStatus.FAILED.value,
            error_message=str(exc),
            sent_by_user_id=current_user.id,
            sent_by_name=current_user.full_name,
        )
        db.add(log)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    log = EmailLog(
        email_type=EmailType.QUOTATION.value,
        quotation_id=quote.id,
        document_number=quote.quotation_number,
        recipient_email=validated_to,
        subject=subject,
        status=EmailDeliveryStatus.SENT.value,
        sent_by_user_id=current_user.id,
        sent_by_name=current_user.full_name,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return EmailSendResponse(
        success=True,
        message=f"Quotation {quote.quotation_number} sent to {validated_to}.",
        log=EmailLogResponse.model_validate(log),
    )


@router.post(
    "/invoices/{invoice_id}/send-email",
    response_model=EmailSendResponse,
    tags=["Commercial: Email Delivery"],
)
async def send_invoice_email_endpoint(
    invoice_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER))],
    email_service: Annotated[EmailService, Depends(get_email_service)],
    recipient_email: str = Form(...),
    pdf_file: Optional[UploadFile] = File(None),
    force_resend: bool = Form(False),
):
    """Send an official invoice PDF email to a customer (founders/admins only, explicit send)."""
    inv_res = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    invoice = inv_res.scalar_one_or_none()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    try:
        validated_to = validate_email_address(recipient_email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    pdf_bytes = await _validate_pdf_upload(pdf_file)

    # Duplicate-send safeguard unless admin explicitly confirms resend
    if not force_resend:
        existing_res = await db.execute(
            select(EmailLog).where(
                EmailLog.invoice_id == invoice.id,
                EmailLog.email_type == EmailType.INVOICE.value,
                EmailLog.status == EmailDeliveryStatus.SENT.value,
            )
            .order_by(desc(EmailLog.created_at))
            .limit(1)
        )
        if existing_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This invoice has already been emailed. Confirm resend to send it again.",
            )

    subject = f"Vision Craft | Invoice #{invoice.invoice_number} (Do Not Reply)"

    try:
        validated_to, subject = await email_service.send_invoice_email(
            recipient_email=validated_to,
            customer_name=invoice.customer_name,
            invoice_number=invoice.invoice_number,
            pdf_bytes=pdf_bytes,
            total_amount_lkr=Decimal(str(invoice.total_amount_lkr)) if invoice.total_amount_lkr is not None else None,
        )
    except EmailConfigurationError as exc:
        log = EmailLog(
            email_type=EmailType.INVOICE.value,
            invoice_id=invoice.id,
            quotation_id=invoice.quotation_id,
            document_number=invoice.invoice_number,
            recipient_email=validated_to,
            subject=subject,
            status=EmailDeliveryStatus.FAILED.value,
            error_message=str(exc),
            sent_by_user_id=current_user.id,
            sent_by_name=current_user.full_name,
        )
        db.add(log)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except EmailDeliveryError as exc:
        log = EmailLog(
            email_type=EmailType.INVOICE.value,
            invoice_id=invoice.id,
            quotation_id=invoice.quotation_id,
            document_number=invoice.invoice_number,
            recipient_email=validated_to,
            subject=subject,
            status=EmailDeliveryStatus.FAILED.value,
            error_message=str(exc),
            sent_by_user_id=current_user.id,
            sent_by_name=current_user.full_name,
        )
        db.add(log)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    log = EmailLog(
        email_type=EmailType.INVOICE.value,
        invoice_id=invoice.id,
        quotation_id=invoice.quotation_id,
        document_number=invoice.invoice_number,
        recipient_email=validated_to,
        subject=subject,
        status=EmailDeliveryStatus.SENT.value,
        sent_by_user_id=current_user.id,
        sent_by_name=current_user.full_name,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return EmailSendResponse(
        success=True,
        message=f"Invoice {invoice.invoice_number} sent to {validated_to}.",
        log=EmailLogResponse.model_validate(log),
    )




