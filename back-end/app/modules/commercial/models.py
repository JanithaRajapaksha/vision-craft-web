"""Commercial Module: Quotations, Orders, and Client Management."""
import enum
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import String, DateTime, Numeric, Integer, Text, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class QuotationStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ESTIMATE = "ESTIMATE"
    PENDING_REVIEW = "PENDING_REVIEW"
    ESTIMATE_ACCEPTED = "ESTIMATE_ACCEPTED"
    PRICE_REVISED = "PRICE_REVISED"
    CONFIRMED = "CONFIRMED"
    INVOICED = "INVOICED"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class InvoiceStatus(str, enum.Enum):
    ISSUED = "ISSUED"
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class OrderStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class PaymentStatus(str, enum.Enum):
    UNPAID = "UNPAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    quotations: Mapped[List["Quotation"]] = relationship("Quotation", back_populates="client")
    orders: Mapped[List["Order"]] = relationship("Order", back_populates="client")


class Quotation(Base):
    __tablename__ = "quotations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    quotation_number: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    client_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    
    status: Mapped[str] = mapped_column(String(30), default=QuotationStatus.DRAFT.value, nullable=False)
    subtotal_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    
    # Workflow fields: Estimate vs Final Price
    estimated_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    final_amount_lkr: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    price_revision_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price_revisions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    technical_details: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    approved_by_partner: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    estimate_notice: Mapped[str] = mapped_column(
        Text,
        default="Notice: This quotation is an initial estimate. The final price may change after technical review of 3D geometry, toolpaths, or production requirements.",
        nullable=False,
    )
    
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_partner: Mapped[str] = mapped_column(String(100), default="Janitha", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    client: Mapped[Optional["Client"]] = relationship("Client", back_populates="quotations")
    items: Mapped[List["QuotationItem"]] = relationship(
        "QuotationItem", back_populates="quotation", cascade="all, delete-orphan", lazy="selectin"
    )
    order: Mapped[Optional["Order"]] = relationship("Order", back_populates="quotation", uselist=False)
    invoice: Mapped[Optional["Invoice"]] = relationship(
        "Invoice", back_populates="quotation", uselist=False, lazy="selectin"
    )


class QuotationItem(Base):
    __tablename__ = "quotation_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    quotation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slicing_job_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("slicing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # 3D specs
    material: Mapped[str] = mapped_column(String(50), default="PLA+", nullable=False)
    layer_height_mm: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("0.20"), nullable=False)
    filament_grams: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_price_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)

    quotation: Mapped["Quotation"] = relationship("Quotation", back_populates="items")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    order_number: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    quotation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("quotations.id", ondelete="SET NULL"), nullable=True
    )
    client_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True
    )
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    order_type: Mapped[str] = mapped_column(String(50), default="3D_PRINTING", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=OrderStatus.QUEUED.value, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), default=PaymentStatus.UNPAID.value, nullable=False)
    paid_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    payment_method: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_collected_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    total_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    
    # Workflow fields: Estimate vs Final Price
    estimated_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    final_amount_lkr: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    price_revision_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price_revisions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    technical_details: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    approved_by_partner: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="SET NULL", use_alter=True), nullable=True)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assigned_partner: Mapped[str] = mapped_column(String(100), default="Janitha", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    client: Mapped[Optional["Client"]] = relationship("Client", back_populates="orders")
    quotation: Mapped[Optional["Quotation"]] = relationship("Quotation", back_populates="order")
    invoice: Mapped[Optional["Invoice"]] = relationship("Invoice", foreign_keys=[invoice_id], uselist=False, lazy="selectin")
    items: Mapped[List["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slicing_job_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("slicing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    material: Mapped[str] = mapped_column(String(50), default="PLA+", nullable=False)
    layer_height_mm: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("0.20"), nullable=False)
    filament_grams: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_price_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)

    order: Mapped["Order"] = relationship("Order", back_populates="items")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    invoice_number: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    quotation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=True, unique=True
    )
    order_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="SET NULL", use_alter=True), nullable=True
    )
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    subtotal_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_amount_lkr: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)

    status: Mapped[str] = mapped_column(String(30), default=InvoiceStatus.ISSUED.value, nullable=False)
    issue_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_partner: Mapped[str] = mapped_column(String(100), default="Janitha", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    quotation: Mapped[Optional["Quotation"]] = relationship("Quotation", back_populates="invoice")
    order: Mapped[Optional["Order"]] = relationship("Order", foreign_keys=[order_id], uselist=False)


class BusinessSetting(Base):
    __tablename__ = "business_settings"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class EmailType(str, enum.Enum):
    QUOTATION = "QUOTATION"
    INVOICE = "INVOICE"


class EmailDeliveryStatus(str, enum.Enum):
    SENT = "SENT"
    FAILED = "FAILED"


class EmailLog(Base):
    """Audit log of quotation and invoice emails sent to customers."""
    __tablename__ = "email_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    quotation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("quotations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    invoice_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sent_by_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )



