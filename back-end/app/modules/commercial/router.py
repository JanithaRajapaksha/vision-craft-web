"""Commercial Router: Quotations, Orders, and Slicing integration."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_user, require_roles
from app.modules.auth.models import User, UserRole
from app.modules.printing_3d.models import SlicingJob, CadModel
from app.modules.founders.models import Founder, CustomerPaymentReceipt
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
)
from app.modules.commercial.schemas import (
    CreateQuoteFromSliceRequest,
    CreateOrderFromSliceRequest,
    CreateCustomerInquiryRequest,
    ReviseQuotationPriceRequest,
    ConfirmPriceRequest,
    GenerateInvoiceRequest,
    InvoiceResponse,
    RecordPaymentRequest,
    UpdateOrderStatusRequest,
    QuotationResponse,
    OrderResponse,
)

router = APIRouter(prefix="/commercial", tags=["Commercial: Quotations & Orders"])


async def get_next_quotation_number(db: AsyncSession) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"QT-{year}-"
    query = select(func.count(Quotation.id)).where(Quotation.quotation_number.like(f"{prefix}%"))
    result = await db.execute(query)
    count = result.scalar() or 0
    return f"{prefix}{count + 1:04d}"


async def get_next_order_number(db: AsyncSession) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"ORD-{year}-"
    query = select(func.count(Order.id)).where(Order.order_number.like(f"{prefix}%"))
    result = await db.execute(query)
    count = result.scalar() or 0
    return f"{prefix}{count + 1:04d}"


async def get_next_invoice_number(db: AsyncSession) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"INV-{year}-"
    query = select(func.count(Invoice.id)).where(Invoice.invoice_number.like(f"{prefix}%"))
    result = await db.execute(query)
    count = result.scalar() or 0
    return f"{prefix}{count + 1:04d}"


@router.post("/quotations/from-slice", response_model=QuotationResponse, status_code=status.HTTP_201_CREATED)
async def create_quotation_from_slice(
    payload: CreateQuoteFromSliceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Create an initial estimated VisionCraft quotation directly from an FDM Slicing Job. Available to guests and registered customers."""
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

    unit_price = Decimal(str(job.calculated_price_lkr))
    total_price = (unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))
    hours = (Decimal(str(job.estimated_duration_seconds)) / Decimal("3600.0")).quantize(Decimal("0.01"))

    item_title = payload.custom_title or f"3D Print: {job.cad_model.original_filename if job.cad_model else 'Model.stl'}"

    tech_details = {
        "cad_filename": job.cad_model.original_filename if job.cad_model else "Model.stl",
        "dimensions_x_mm": str(job.cad_model.bounding_box_x_mm) if job.cad_model else "0",
        "dimensions_y_mm": str(job.cad_model.bounding_box_y_mm) if job.cad_model else "0",
        "dimensions_z_mm": str(job.cad_model.bounding_box_z_mm) if job.cad_model else "0",
        "volume_cm3": str(job.cad_model.mesh_volume_cm3) if job.cad_model else "0",
        "material": job.material_type,
        "layer_height_mm": str(job.layer_height_mm),
        "infill_percentage": job.infill_percentage,
        "filament_grams": str(job.filament_used_grams),
        "estimated_duration_seconds": job.estimated_duration_seconds,
        "estimated_hours": str(hours),
        "rate_per_gram_lkr": str(job.rate_per_gram_lkr),
        "estimated_price_lkr": str(total_price),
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
        estimate_notice="Notice: This quotation is an initial estimate. The final price may change after engineering review of 3D geometry, toolpaths, or production requirements.",
        valid_until=valid_until,
        notes=payload.notes,
        created_by_partner=payload.created_by_partner or (current_user.full_name if current_user else "Guest Checkout"),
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
        unit_price_lkr=unit_price,
        total_price_lkr=total_price,
    )
    db.add(item)
    await db.commit()
    await db.refresh(quotation)

    return quotation


@router.post("/orders/from-slice", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order_from_slice(
    payload: CreateOrderFromSliceRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Optional[User], Depends(get_optional_user)] = None,
):
    """Add a sliced 3D model directly to an active production Order. Available to guests and registered customers."""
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

    order_number = await get_next_order_number(db)
    now = datetime.now(timezone.utc)

    unit_price = Decimal(str(job.calculated_price_lkr))
    total_price = (unit_price * Decimal(str(payload.quantity))).quantize(Decimal("0.01"))
    hours = (Decimal(str(job.estimated_duration_seconds)) / Decimal("3600.0")).quantize(Decimal("0.01"))

    item_title = payload.custom_title or f"3D Print: {job.cad_model.original_filename if job.cad_model else 'Model.stl'}"

    tech_details = {
        "cad_filename": job.cad_model.original_filename if job.cad_model else "Model.stl",
        "dimensions_x_mm": str(job.cad_model.bounding_box_x_mm) if job.cad_model else "0",
        "dimensions_y_mm": str(job.cad_model.bounding_box_y_mm) if job.cad_model else "0",
        "dimensions_z_mm": str(job.cad_model.bounding_box_z_mm) if job.cad_model else "0",
        "volume_cm3": str(job.cad_model.mesh_volume_cm3) if job.cad_model else "0",
        "material": job.material_type,
        "layer_height_mm": str(job.layer_height_mm),
        "infill_percentage": job.infill_percentage,
        "filament_grams": str(job.filament_used_grams),
        "estimated_duration_seconds": job.estimated_duration_seconds,
        "estimated_hours": str(hours),
        "rate_per_gram_lkr": str(job.rate_per_gram_lkr),
        "estimated_price_lkr": str(total_price),
    }

    # Submitting an order creates an unpaid production order, NOT an assumed final bill
    order = Order(
        id=str(uuid.uuid4()),
        order_number=order_number,
        order_type="3D_PRINTING",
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
        unit_price_lkr=unit_price,
        total_price_lkr=total_price,
    )
    db.add(item)
    await db.commit()
    await db.refresh(order)

    return order
    await db.refresh(order)

    return order


@router.get("/my-quotations", response_model=List[QuotationResponse])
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
    return result.scalars().all()


@router.get("/my-orders", response_model=List[OrderResponse])
@router.get("/orders/my-orders", response_model=List[OrderResponse])
async def list_my_orders(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Retrieve all production orders associated with the currently authenticated customer."""
    query = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.customer_email == current_user.email)
        .order_by(desc(Order.created_at))
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/customer-request", response_model=QuotationResponse, status_code=status.HTTP_201_CREATED)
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
    return quotation


@router.get("/quotations", response_model=List[QuotationResponse])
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
    return result.scalars().all()


@router.get("/quotations/{quotation_id}", response_model=QuotationResponse)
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
    return quote


@router.post("/quotations/{quotation_id}/accept-estimate", response_model=QuotationResponse)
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
    return quote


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

    # If revised price differs from estimate, customer must approve; otherwise confirmed
    if quote.estimated_amount_lkr > 0 and quote.final_amount_lkr != quote.estimated_amount_lkr:
        quote.status = QuotationStatus.PRICE_REVISED.value
    else:
        quote.status = QuotationStatus.CONFIRMED.value

    await db.commit()
    await db.refresh(quote)
    return quote


@router.post("/quotations/{quotation_id}/customer-confirm-revision", response_model=QuotationResponse)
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
    return quote


@router.post("/quotations/{quotation_id}/customer-reject-revision", response_model=QuotationResponse)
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
    return quote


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

    # Require price confirmation if revised
    if quote.status == QuotationStatus.PRICE_REVISED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot issue official invoice: revised price is pending customer approval.",
        )

    now = datetime.now(timezone.utc)
    due_date = now + timedelta(days=payload.due_days)
    invoice_number = await get_next_invoice_number(db)
    final_amount = quote.final_amount_lkr or quote.total_amount_lkr

    invoice = Invoice(
        id=str(uuid.uuid4()),
        invoice_number=invoice_number,
        quotation_id=quote.id,
        order_id=quote.order.id if quote.order else None,
        customer_name=quote.customer_name,
        customer_phone=quote.customer_phone,
        customer_email=quote.customer_email,
        subtotal_lkr=final_amount,
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=final_amount,
        status=InvoiceStatus.ISSUED.value,
        issue_date=now,
        due_date=due_date,
        notes=payload.notes or quote.notes,
        created_by_partner=current_user.full_name,
        created_at=now,
    )
    db.add(invoice)
    quote.status = QuotationStatus.INVOICED.value
    if quote.order:
        quote.order.invoice_id = invoice.id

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


@router.get("/my-invoices", response_model=List[InvoiceResponse])
async def list_my_invoices(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Customer retrieves all official invoices issued to them."""
    query = (
        select(Invoice)
        .where(Invoice.customer_email == current_user.email)
        .order_by(desc(Invoice.created_at))
    )
    res = await db.execute(query)
    return res.scalars().all()


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice_by_id(
    invoice_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Get single official invoice by ID."""
    query = select(Invoice).where(Invoice.id == invoice_id)
    res = await db.execute(query)
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    if current_user.role == UserRole.CUSTOMER.value and inv.customer_email != current_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    return inv


@router.get("/orders", response_model=List[OrderResponse])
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
    return result.scalars().all()


@router.get("/orders/{order_id}", response_model=OrderResponse)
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

    return order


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

    if order.estimated_amount_lkr > 0 and order.final_amount_lkr != order.estimated_amount_lkr:
        order.status = "PRICE_REVISED"
    else:
        order.status = OrderStatus.QUEUED.value

    await db.commit()
    await db.refresh(order)
    return order


@router.post("/orders/{order_id}/customer-confirm-revision", response_model=OrderResponse)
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
    return order


@router.post("/orders/{order_id}/customer-reject-revision", response_model=OrderResponse)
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
    return order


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

    if order.status == "PRICE_REVISED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot issue official invoice: revised price is pending customer approval.")

    now = datetime.now(timezone.utc)
    due_date = now + timedelta(days=payload.due_days)
    invoice_number = await get_next_invoice_number(db)
    final_amount = order.final_amount_lkr or order.total_amount_lkr

    invoice = Invoice(
        id=str(uuid.uuid4()),
        invoice_number=invoice_number,
        quotation_id=None,
        order_id=order.id,
        customer_name=order.customer_name,
        customer_phone=order.customer_phone,
        customer_email=order.customer_email,
        subtotal_lkr=final_amount,
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=final_amount,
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


@router.patch("/orders/{order_id}/payment", response_model=OrderResponse)
@router.post("/orders/{order_id}/record-payment", response_model=OrderResponse)
async def record_order_payment(
    order_id: str,
    payload: RecordPaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Update payment status (UNPAID, PARTIALLY_PAID, PAID) and record receipt method with founder ledger tracking."""
    query = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.invoice), selectinload(Order.quotation).selectinload(Quotation.invoice))
        .where(Order.id == order_id)
    )
    res = await db.execute(query)
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    # Prevent accidental duplicate full payment submission
    if order.payment_status == PaymentStatus.PAID.value and payload.payment_status != PaymentStatus.UNPAID.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order is already fully paid. Duplicate payment recording prevented.",
        )

    now = datetime.now(timezone.utc)
    collector_name = payload.payment_collected_by or current_user.full_name
    order.payment_collected_by = collector_name
    order.payment_method = payload.payment_method

    # Determine status if not explicitly specified
    status_to_apply = payload.payment_status
    if not status_to_apply:
        if payload.paid_amount_lkr is not None:
            if (order.paid_amount_lkr + payload.paid_amount_lkr) >= order.total_amount_lkr:
                status_to_apply = PaymentStatus.PAID.value
            else:
                status_to_apply = PaymentStatus.PARTIALLY_PAID.value
        else:
            status_to_apply = PaymentStatus.PAID.value

    if status_to_apply == "PAID":
        unpaid = order.total_amount_lkr - order.paid_amount_lkr
        payment_amount = payload.paid_amount_lkr or (unpaid if unpaid > 0 else order.total_amount_lkr)
        order.paid_amount_lkr = order.total_amount_lkr
        order.payment_status = PaymentStatus.PAID.value
        order.paid_at = now
    elif status_to_apply == "PARTIALLY_PAID":
        payment_amount = payload.paid_amount_lkr or Decimal("0.00")
        order.paid_amount_lkr += payment_amount
        if order.paid_amount_lkr >= order.total_amount_lkr:
            order.payment_status = PaymentStatus.PAID.value
        else:
            order.payment_status = PaymentStatus.PARTIALLY_PAID.value
        order.paid_at = now
    else:  # UNPAID
        payment_amount = Decimal("0.00")
        order.paid_amount_lkr = Decimal("0.00")
        order.payment_status = PaymentStatus.UNPAID.value
        order.payment_collected_by = None
        order.paid_at = None

    # Record CustomerPaymentReceipt for founder accounting
    if payment_amount > Decimal("0.00"):
        f_query = select(Founder).where(Founder.display_name == collector_name)
        f_res = await db.execute(f_query)
        founder = f_res.scalar_one_or_none()
        if not founder:
            f_res2 = await db.execute(select(Founder).limit(1))
            founder = f_res2.scalar_one_or_none()

        if founder:
            year = now.year
            rcpt_prefix = f"RCPT-{year}-"
            rcpt_count_query = select(func.count(CustomerPaymentReceipt.id)).where(CustomerPaymentReceipt.receipt_number.like(f"{rcpt_prefix}%"))
            rcpt_count_res = await db.execute(rcpt_count_query)
            rcpt_count = rcpt_count_res.scalar() or 0
            rcpt_num = f"{rcpt_prefix}{rcpt_count + 1:04d}"

            invoice_id = order.invoice_id or (order.quotation.invoice.id if order.quotation and order.quotation.invoice else None)
            receipt = CustomerPaymentReceipt(
                id=str(uuid.uuid4()),
                receipt_number=rcpt_num,
                order_id=order.id,
                invoice_id=invoice_id,
                collected_by_founder_id=founder.id,
                amount=payment_amount,
                payment_method=payload.payment_method or "Bank Transfer",
                payment_date=now,
                notes=f"Payment collected by {collector_name} for order {order.order_number}",
                recorded_by_id=current_user.id,
                created_at=now,
            )
            db.add(receipt)

    # Sync linked invoice status
    linked_invoice = order.invoice or (order.quotation.invoice if order.quotation and order.quotation.invoice else None)
    if linked_invoice and order.paid_amount_lkr >= order.total_amount_lkr:
        linked_invoice.status = InvoiceStatus.PAID.value

    await db.commit()
    await db.refresh(order)
    return order



