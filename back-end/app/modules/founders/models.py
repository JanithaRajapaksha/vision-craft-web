"""Four-Founder / Partner Financial Models."""
import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    Sequence,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class ExpenseClaimStatus(str, enum.Enum):
    POSTED = "POSTED"
    VOIDED = "VOIDED"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REIMBURSED = "REIMBURSED"
    CONVERTED_TO_EQUITY = "CONVERTED_TO_EQUITY"
    REJECTED = "REJECTED"


class DistributionStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PENDING_SIGNATURES = "PENDING_SIGNATURES"
    APPROVED = "APPROVED"
    EXECUTED = "EXECUTED"
    CANCELLED = "CANCELLED"


class Founder(Base):
    __tablename__ = "founders"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)  # Janitha, Lalitha, etc.
    ownership_percentage: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("25.00"), nullable=False
    )
    profit_share_percentage: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("25.00"), nullable=False
    )
    capital_account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    drawings_account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    payable_account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    active_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True, default=date.today)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="founder_profile")
    personal_expenses: Mapped[list["FounderPersonalExpense"]] = relationship(
        "FounderPersonalExpense", back_populates="founder"
    )
    profit_shares: Mapped[list["FounderProfitShare"]] = relationship(
        "FounderProfitShare", back_populates="founder"
    )


class FounderPersonalExpense(Base):
    __tablename__ = "founder_personal_expenses"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    expense_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    vendor: Mapped[str] = mapped_column(String(200), nullable=False)
    category_account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    receipt_file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), default=ExpenseClaimStatus.POSTED.value, nullable=False, index=True
    )
    approved_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True
    )
    split_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, default="EQUAL")
    split_inputs: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    voided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    void_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    founder: Mapped["Founder"] = relationship("Founder", back_populates="personal_expenses")


class ProfitDistributionRun(Base):
    __tablename__ = "profit_distribution_runs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    net_operating_profit: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    working_capital_reserve_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("20.00"), nullable=False
    )
    working_capital_reserve_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), nullable=False
    )
    tax_reserve_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("15.00"), nullable=False
    )
    tax_reserve_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), nullable=False
    )
    distributable_profit_pool: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), default=DistributionStatus.DRAFT.value, nullable=False, index=True
    )
    required_signatures: Mapped[int] = mapped_column(default=4, nullable=False)
    signatures_collected: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    journal_entry_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    shares: Mapped[list["FounderProfitShare"]] = relationship(
        "FounderProfitShare", back_populates="distribution_run", cascade="all, delete-orphan"
    )


class FounderProfitShare(Base):
    __tablename__ = "founder_profit_shares"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    profit_distribution_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("profit_distribution_runs.id", ondelete="CASCADE"), nullable=False
    )
    founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False
    )
    profit_share_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    share_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    paid_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    distribution_run: Mapped["ProfitDistributionRun"] = relationship(
        "ProfitDistributionRun", back_populates="shares"
    )
    founder: Mapped["Founder"] = relationship("Founder", back_populates="profit_shares")


class FounderSettlementStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"


class FounderSettlement(Base):
    __tablename__ = "founder_settlements"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    settlement_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    from_founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    to_founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), default=FounderSettlementStatus.CONFIRMED.value, nullable=False, index=True
    )
    recorded_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    from_founder: Mapped["Founder"] = relationship("Founder", foreign_keys=[from_founder_id])
    to_founder: Mapped["Founder"] = relationship("Founder", foreign_keys=[to_founder_id])


class FounderContribution(Base):
    __tablename__ = "founder_contributions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    contribution_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    contribution_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    founder: Mapped["Founder"] = relationship("Founder")


class FounderWithdrawal(Base):
    __tablename__ = "founder_withdrawals"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    withdrawal_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    withdrawal_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    founder: Mapped["Founder"] = relationship("Founder")


class CustomerPaymentReceipt(Base):
    __tablename__ = "customer_payment_receipts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    receipt_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    order_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    invoice_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    collected_by_founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(100), default="Cash", nullable=False)
    payment_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recorded_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )
    request_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    voided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    void_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    founder: Mapped["Founder"] = relationship("Founder")


class SharedEventKind(str, enum.Enum):
    EXPENSE = "EXPENSE"
    INCOME = "INCOME"
    TRANSFER = "TRANSFER"


class SplitMethod(str, enum.Enum):
    EQUAL = "EQUAL"
    EXACT = "EXACT"
    PERCENT = "PERCENT"
    SHARES = "SHARES"


shared_events_seq = Sequence("shared_events_seq", start=1, increment=1)


class DirectExpense(Base):
    __tablename__ = "direct_expenses"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    expense_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    paid_by_founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    expense_account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    vendor: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    receipt_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    split_method: Mapped[str] = mapped_column(String(20), nullable=False, default=SplitMethod.EQUAL.value)
    split_inputs: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    voided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    void_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_direct_expenses_amount_positive"),
    )

    paid_by_founder: Mapped["Founder"] = relationship("Founder")


class SharedEvent(Base):
    __tablename__ = "shared_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    seq: Mapped[int] = mapped_column(BigInteger, shared_events_seq, unique=True, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    actor_founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    counterparty_founder_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    split_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reversal_of_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("shared_events.id", ondelete="RESTRICT"), nullable=True, unique=True
    )
    journal_entry_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_shared_events_amount_positive"),
        CheckConstraint("kind IN ('EXPENSE', 'INCOME', 'TRANSFER')", name="chk_shared_events_kind_valid"),
        Index(
            "uq_shared_events_active_source",
            "source_type",
            "source_id",
            unique=True,
            postgresql_where=text("reversal_of_id IS NULL"),
            sqlite_where=text("reversal_of_id IS NULL"),
        ),
    )

    entries: Mapped[list["SharedEventEntry"]] = relationship(
        "SharedEventEntry", back_populates="event", cascade="all, delete-orphan"
    )
    actor_founder: Mapped["Founder"] = relationship("Founder", foreign_keys=[actor_founder_id])
    counterparty_founder: Mapped[Optional["Founder"]] = relationship(
        "Founder", foreign_keys=[counterparty_founder_id]
    )


class SharedEventEntry(Base):
    __tablename__ = "shared_event_entries"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shared_events.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    founder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("founders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    share_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)

    __table_args__ = (
        UniqueConstraint("event_id", "founder_id", name="uq_shared_event_entries_event_founder"),
    )

    event: Mapped["SharedEvent"] = relationship("SharedEvent", back_populates="entries")
    founder: Mapped["Founder"] = relationship("Founder")


