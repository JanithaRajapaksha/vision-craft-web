"""Commercial Module Pydantic Schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, field_validator


def _validate_two_decimals_optional(v: Optional[Decimal]) -> Optional[Decimal]:
    if v is None:
        return v
    cents = v * 100
    if cents != cents.to_integral_value():
        raise ValueError("Amount cannot have more than 2 decimal places.")
    return v.quantize(Decimal("0.01"))


class CreateQuoteFromSliceRequest(BaseModel):
    slicing_job_id: str
    customer_name: str = Field(..., min_length=2, max_length=200)
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=1000)
    custom_title: Optional[str] = None
    notes: Optional[str] = None
    created_by_partner: str = "Janitha"


class CreateOrderFromSliceRequest(BaseModel):
    slicing_job_id: str
    customer_name: str = Field(..., min_length=2, max_length=200)
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=1000)
    custom_title: Optional[str] = None
    notes: Optional[str] = None
    assigned_partner: str = "Janitha"
    payment_status: str = "UNPAID"
    payment_method: Optional[str] = None


class CreateCustomerInquiryRequest(BaseModel):
    service_type: str = "3D_PRINTING"  # 3D_PRINTING, PCB_DESIGN, CUSTOM_ENCLOSURE, ELECTRONICS, CAD_MODEL
    title: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=10000)
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    notes: Optional[str] = None


class RecordPaymentRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    amount: Optional[Decimal] = Field(default=None, gt=0, description="Incremental payment amount in LKR")
    payment_status: Optional[str] = Field(default=None, description="Deprecated; status is derived from receipts")
    paid_amount_lkr: Optional[Decimal] = Field(default=None, alias="amount_paid_lkr")
    collected_by_founder_id: Optional[str] = Field(default=None, description="Founder ID who collected payment")
    payment_method: str = "Cash"
    payment_collected_by: Optional[str] = Field(default=None, alias="collected_by_partner")
    received_on: Optional[date] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    notes: Optional[str] = None

    @field_validator("amount", "paid_amount_lkr")
    @classmethod
    def check_precision(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        return _validate_two_decimals_optional(v)


class DirectPaymentRequest(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=2, max_length=500)
    service_type: str = Field(default="3D_PRINTING")
    amount: Decimal = Field(..., gt=0)
    collected_by_founder_id: str
    payment_method: str = "Cash"
    received_on: Optional[date] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=128)

    @field_validator("amount")
    @classmethod
    def check_direct_precision(cls, v: Decimal) -> Decimal:
        checked = _validate_two_decimals_optional(v)
        assert checked is not None
        return checked

    @field_validator("customer_name", "description")
    @classmethod
    def check_non_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped


class VoidPaymentRequest(BaseModel):
    reason: str = Field(..., min_length=2)

    @field_validator("reason")
    @classmethod
    def check_reason_not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if len(stripped) < 2:
            raise ValueError("Reason must be at least 2 non-whitespace characters.")
        return stripped


class PaymentReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    receipt_number: str
    order_id: Optional[str] = None
    invoice_id: Optional[str] = None
    collected_by_founder_id: str
    collected_by_name: Optional[str] = None
    recorded_by_id: Optional[str] = None
    recorded_by_name: Optional[str] = None
    amount: Decimal
    payment_method: str
    payment_date: datetime
    idempotency_key: Optional[str] = None
    voided_at: Optional[datetime] = None
    voided_by_id: Optional[str] = None
    voided_by_name: Optional[str] = None
    void_reason: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime


class UpdateOrderStatusRequest(BaseModel):
    status: str = Field(..., description="QUEUED, IN_PROGRESS, COMPLETED, DELIVERED, CANCELLED")
    override_workflow: bool = Field(default=False, description="Explicit founder override to bypass completion requirements")


class QuotationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    quotation_id: str
    slicing_job_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    material: str
    layer_height_mm: Decimal
    filament_grams: Decimal
    estimated_hours: Decimal
    quantity: int
    unit_price_lkr: Decimal
    total_price_lkr: Decimal


class ReviseQuotationPriceRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    final_amount_lkr: Decimal = Field(..., gt=0, alias="revised_amount_lkr")
    price_revision_notes: Optional[str] = Field(default=None, alias="revision_notes")


class ConfirmPriceRequest(BaseModel):
    confirmed: bool = True
    notes: Optional[str] = None


class GenerateInvoiceRequest(BaseModel):
    due_days: int = Field(default=14, ge=1, le=90)
    notes: Optional[str] = None
    discount_lkr: Decimal = Field(default=Decimal("0.00"), ge=0)


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    invoice_number: str
    quotation_id: Optional[str] = None
    order_id: Optional[str] = None
    customer_name: str
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    subtotal_lkr: Decimal
    discount_lkr: Decimal
    total_amount_lkr: Decimal
    status: str
    issue_date: datetime
    due_date: datetime
    notes: Optional[str] = None
    created_by_partner: str
    created_at: datetime


class QuotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    quotation_number: str
    client_id: Optional[str] = None
    customer_name: str
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    status: str
    subtotal_lkr: Decimal
    discount_lkr: Decimal
    total_amount_lkr: Decimal
    estimated_amount_lkr: Decimal = Decimal("0.00")
    final_amount_lkr: Optional[Decimal] = None
    price_revision_notes: Optional[str] = None
    price_revisions: List[dict] = []
    technical_details: Optional[dict] = None
    approved_by_partner: Optional[str] = None
    estimate_notice: str = "Notice: This quotation is an initial estimate. The final price may change after technical review."
    valid_until: datetime
    notes: Optional[str] = None
    created_by_partner: str
    created_at: datetime
    items: List[QuotationItemResponse] = []
    invoice: Optional[InvoiceResponse] = None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    slicing_job_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    material: str
    layer_height_mm: Decimal
    filament_grams: Decimal
    estimated_hours: Decimal
    quantity: int
    unit_price_lkr: Decimal
    total_price_lkr: Decimal


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_number: str
    order_type: str = "3D_PRINTING"
    quotation_id: Optional[str] = None
    client_id: Optional[str] = None
    customer_name: str
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    status: str
    payment_status: str = "UNPAID"
    paid_amount_lkr: Decimal = Decimal("0.00")
    payment_method: Optional[str] = None
    payment_collected_by: Optional[str] = None
    paid_at: Optional[datetime] = None
    estimated_amount_lkr: Decimal = Decimal("0.00")
    total_amount_lkr: Decimal
    final_amount_lkr: Optional[Decimal] = None
    price_revision_notes: Optional[str] = None
    price_revisions: List[dict] = []
    technical_details: Optional[dict] = None
    approved_by_partner: Optional[str] = None
    invoice_id: Optional[str] = None
    notes: Optional[str] = None
    assigned_partner: str
    created_at: datetime
    items: List[OrderItemResponse] = []
    invoice: Optional[InvoiceResponse] = None


class EmailLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email_type: str
    quotation_id: Optional[str] = None
    invoice_id: Optional[str] = None
    document_number: str
    recipient_email: str
    subject: str
    status: str
    error_message: Optional[str] = None
    sent_by_user_id: Optional[str] = None
    sent_by_name: Optional[str] = None
    created_at: datetime


class EmailStatusResponse(BaseModel):
    configured: bool
    host: str
    port: int
    from_name: str
    has_username: bool


class EmailSendResponse(BaseModel):
    success: bool
    message: str
    log: EmailLogResponse

