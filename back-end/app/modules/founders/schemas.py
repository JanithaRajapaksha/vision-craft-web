"""Four-Founder / Partner Pydantic Schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator


def _validate_two_decimals(v: Decimal) -> Decimal:
    cents = v * 100
    if cents != cents.to_integral_value():
        raise ValueError("Amount cannot have more than 2 decimal places.")
    return v.quantize(Decimal("0.01"))


class VoidReasonRequest(BaseModel):
    reason: str = Field(..., min_length=2)

    @field_validator("reason")
    @classmethod
    def check_reason_not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if len(stripped) < 2:
            raise ValueError("Reason must be at least 2 non-whitespace characters.")
        return stripped


class FounderSummary(BaseModel):
    id: str
    user_id: str
    display_name: str
    ownership_percentage: Decimal
    profit_share_percentage: Decimal
    capital_balance: Decimal
    drawings_balance: Decimal
    amount_due_reimbursement: Decimal

    model_config = ConfigDict(from_attributes=True)


class PersonalExpenseClaimCreate(BaseModel):
    vendor: str
    category_account_id: str
    amount: Decimal = Field(gt=0, description="Amount in LKR paid from personal funds")
    description: str
    purchase_date: Optional[date] = None
    split_method: str = "EQUAL"
    split_inputs: Optional[dict] = None

    @field_validator("amount")
    @classmethod
    def check_amount_precision(cls, v: Decimal) -> Decimal:
        return _validate_two_decimals(v)


class PersonalExpenseClaimResponse(BaseModel):
    id: str
    expense_number: str
    founder_id: str
    founder_name: str
    vendor: str
    category_account_id: str
    category_account_name: Optional[str] = None
    amount: Decimal
    description: str
    receipt_file_path: Optional[str] = None
    status: str
    purchase_date: date
    split_method: Optional[str] = "EQUAL"
    split_inputs: Optional[dict] = None
    approved_by_id: Optional[str] = None
    added_by_id: Optional[str] = None
    added_by_name: Optional[str] = None
    voided_at: Optional[datetime] = None
    voided_by_id: Optional[str] = None
    voided_by_name: Optional[str] = None
    void_reason: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReimbursePaymentRequest(BaseModel):
    payment_account_id: str = Field(description="Company Operating Account ID (e.g. 1011 Company Operating Account)")
    reference_number: Optional[str] = None


class SettlementTransfer(BaseModel):
    from_founder_id: str
    from_founder_name: str
    to_founder_id: str
    to_founder_name: str
    amount_lkr: Decimal
    description: str


class FounderSettlementPosition(BaseModel):
    founder_id: str
    user_id: str
    display_name: str
    ownership_percentage: Decimal
    total_contributed_lkr: Decimal
    personal_expenses_paid_lkr: Decimal
    customer_payments_received_lkr: Decimal = Decimal("0.00")
    withdrawals_lkr: Decimal = Decimal("0.00")
    reimbursements_received_lkr: Decimal = Decimal("0.00")
    settlements_paid_lkr: Decimal = Decimal("0.00")
    settlements_received_lkr: Decimal = Decimal("0.00")
    amounts_owed_to_others_lkr: Decimal = Decimal("0.00")
    amounts_owed_by_others_lkr: Decimal = Decimal("0.00")
    total_net_invested_lkr: Decimal
    fair_share_lkr: Decimal
    net_balance_lkr: Decimal
    current_net_position_lkr: Decimal = Decimal("0.00")
    status: str
    status_label: str
    amount_to_receive_lkr: Decimal
    amount_to_pay_lkr: Decimal
    # Shared-events overview fields (Phase 4)
    expenses_paid_lkr: Decimal = Decimal("0.00")
    expense_share_lkr: Decimal = Decimal("0.00")
    income_collected_lkr: Decimal = Decimal("0.00")
    income_share_lkr: Decimal = Decimal("0.00")
    transfers_sent_lkr: Decimal = Decimal("0.00")
    transfers_received_lkr: Decimal = Decimal("0.00")
    pending_claims_total_lkr: Decimal = Decimal("0.00")


class FounderSettlementRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    settlement_number: str
    from_founder_id: str
    from_founder_name: str
    to_founder_id: str
    to_founder_name: str
    amount_lkr: Decimal
    settlement_date: date
    description: str
    status: str
    recorded_by_name: Optional[str] = None
    confirmed_by_name: Optional[str] = None
    confirmed_at: Optional[datetime] = None
    rejected_by_name: Optional[str] = None
    rejected_at: Optional[datetime] = None
    reject_reason: Optional[str] = None
    created_at: datetime


class CreateSettlementRequest(BaseModel):
    from_founder_id: Optional[str] = None
    to_founder_id: str
    amount_lkr: Decimal = Field(..., gt=0)
    settlement_date: Optional[date] = None
    description: str = Field(..., min_length=2)
    confirmed: bool = False  # Ignored: settlements always start PENDING (D4)

    @field_validator("amount_lkr")
    @classmethod
    def check_amount_precision(cls, v: Decimal) -> Decimal:
        return _validate_two_decimals(v)


class CreateContributionRequest(BaseModel):
    founder_id: Optional[str] = None
    amount_lkr: Decimal = Field(..., gt=0)
    contribution_date: Optional[date] = None
    description: str = "Capital Contribution"


class CreateWithdrawalRequest(BaseModel):
    founder_id: Optional[str] = None
    amount_lkr: Decimal = Field(..., gt=0)
    withdrawal_date: Optional[date] = None
    description: str = "Founder Drawing / Withdrawal"


class FounderFinancialOverview(BaseModel):
    total_pool_invested_lkr: Decimal
    fair_share_per_founder_lkr: Decimal
    positions: List[FounderSettlementPosition]
    simplified_settlement_transfers: List[SettlementTransfer]
    settlements_history: List[FounderSettlementRecord] = []
    total_group_expenditure_lkr: Optional[Decimal] = None
    per_founder_fair_share_lkr: Optional[Decimal] = None
    transfers: Optional[List[SettlementTransfer]] = None
    use_shared_events: bool = False


SplitwiseSettlementOverview = FounderFinancialOverview


class PairBalanceItem(BaseModel):
    founder_id: str
    display_name: str
    amount_lkr: Decimal  # > 0: they owe you, < 0: you owe them
    abs_amount_lkr: Decimal
    direction: str  # "OWED_TO_YOU" | "YOU_OWE"
    label: str


class PersonalActivityItem(BaseModel):
    event_id: str
    seq: int
    kind: str  # "EXPENSE" | "INCOME" | "TRANSFER"
    occurred_on: date
    is_reversal: bool
    title: str
    description: str
    total_amount_lkr: Decimal
    actor_founder_id: str
    actor_founder_name: str
    counterparty_founder_id: Optional[str] = None
    counterparty_founder_name: Optional[str] = None
    involvement: str  # "lent" | "borrowed" | "paid" | "received" | "not_involved"
    label: str  # "you lent" | "you borrowed" | "you paid" | "you received" | "not involved"
    my_amount_lkr: Decimal
    my_net_lkr: Decimal
    source_type: str
    source_id: str


class FounderPersonalSummary(BaseModel):
    founder_id: str
    user_id: str
    display_name: str
    net_balance_lkr: Decimal
    headline: str
    status: str  # "TO_RECEIVE" | "TO_PAY" | "SETTLED"
    pair_balances: List[PairBalanceItem] = []
    pair_sum_lkr: Decimal = Decimal("0.00")
    suggested_transfers: List[PairBalanceItem] = []
    other_group_transfers: List[SettlementTransfer] = []
    activity: List[PersonalActivityItem] = []


class RecordSettlementPaymentRequest(BaseModel):
    from_founder_id: str
    to_founder_id: str
    amount_lkr: Decimal = Field(..., gt=0)
    notes: Optional[str] = None
