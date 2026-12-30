"""Accounting Pydantic Schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator


def _validate_two_decimals(v: Decimal) -> Decimal:
    cents = v * 100
    if cents != cents.to_integral_value():
        raise ValueError("Amount cannot have more than 2 decimal places.")
    return v.quantize(Decimal("0.01"))


class AccountResponse(BaseModel):
    id: str
    code: str
    name: str
    classification: str
    description: Optional[str] = None
    is_active: bool
    current_balance: Decimal

    model_config = ConfigDict(from_attributes=True)


class QuickCompanyExpenseRequest(BaseModel):
    expense_account_id: str = Field(description="Debit Account (OPEX, COGS, or Inventory Asset)")
    paid_by_founder_id: str = Field(description="Founder who paid this expense (required)")
    payment_account_id: Optional[str] = Field(
        default=None, description="Deprecated; direct expenses credit the paying founder's current account."
    )
    amount: Decimal = Field(gt=0, description="Amount in LKR")
    vendor: str
    description: str
    receipt_reference: Optional[str] = None
    occurred_on: Optional[date] = None
    split_method: str = "EQUAL"
    split_inputs: Optional[dict] = None

    @field_validator("amount")
    @classmethod
    def check_amount_precision(cls, v: Decimal) -> Decimal:
        return _validate_two_decimals(v)


class JournalLineResponse(BaseModel):
    id: str
    account_id: str
    account_code: Optional[str] = None
    account_name: Optional[str] = None
    debit: Decimal
    credit: Decimal
    memo: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class JournalEntryResponse(BaseModel):
    id: str
    entry_number: str
    entry_date: date
    description: str
    status: str
    source_document: Optional[str] = None
    lines: List[JournalLineResponse]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReversalRequest(BaseModel):
    reason: str


class IncomeExpenseBreakdown(BaseModel):
    category: str
    amount_lkr: Decimal


class IncomeExpensesResponse(BaseModel):
    period: str  # daily, weekly, monthly, custom
    start_date: date
    end_date: date
    total_income_lkr: Decimal
    total_expenses_lkr: Decimal
    net_amount_lkr: Decimal
    income_breakdown: List[IncomeExpenseBreakdown] = []
    expense_breakdown: List[IncomeExpenseBreakdown] = []


class ReconciliationFounderRow(BaseModel):
    founder_id: str
    display_name: str
    shared_balance_lkr: Decimal
    current_account_lkr: Decimal
    income_share_lkr: Decimal
    expense_share_lkr: Decimal
    expected_balance_lkr: Decimal
    difference_lkr: Decimal


class ReconciliationResponse(BaseModel):
    is_reconciled: bool
    sum_balances_lkr: Decimal
    total_debits_lkr: Decimal
    total_credits_lkr: Decimal
    ledger_balanced: bool
    founders: List[ReconciliationFounderRow]


class ResetTransactionsRequest(BaseModel):
    confirmation: str = Field(description="Must be 'RESET' to confirm backup and transaction reset.")
    reset_order_payments: bool = Field(
        default=True,
        description="Also reset order payment_status to UNPAID and paid_amount_lkr to 0.00.",
    )


class ResetTransactionsResponse(BaseModel):
    backup_filename: str
    backup_size_bytes: int
    total_rows_cleared: int
    cleared_tables: dict[str, int]
    orders_payment_reset: int
    reset_at: datetime
    message: str


class TransactionBackupItem(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime


