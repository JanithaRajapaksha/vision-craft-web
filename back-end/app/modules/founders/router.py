"""Four-Founder / Partner API Router."""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.core.exceptions import DomainException, EntityNotFoundError
from app.modules.auth.models import User, UserRole
from app.modules.accounting.models import Account
from app.modules.accounting.ledger_service import LedgerService
from app.modules.founders.models import (
    Founder,
    FounderPersonalExpense,
    ExpenseClaimStatus,
    FounderSettlement,
    FounderSettlementStatus,
    FounderContribution,
    FounderWithdrawal,
    CustomerPaymentReceipt,
)
from app.modules.founders.schemas import (
    FounderSummary,
    PersonalExpenseClaimCreate,
    PersonalExpenseClaimResponse,
    ReimbursePaymentRequest,
    FounderSettlementPosition,
    FounderFinancialOverview,
    RecordSettlementPaymentRequest,
    SettlementTransfer,
    FounderSettlementRecord,
    CreateSettlementRequest,
    CreateContributionRequest,
    CreateWithdrawalRequest,
)

router = APIRouter(prefix="/founders", tags=["Four-Founder Financial Management"])


async def compute_founder_financial_overview(db: AsyncSession) -> FounderFinancialOverview:
    """
    Computes financial positions among the 4 co-founders:
    - Founder contributions
    - Out-of-pocket expenses paid on behalf of company
    - Customer payments collected by the founder
    - Withdrawals / drawings
    - Reimbursements received
    - Inter-founder settlements paid & received
    Reconciles fair share (25% each) and produces direct inter-founder transfers.
    """
    founders_query = select(Founder).order_by(Founder.created_at)
    result = await db.execute(founders_query)
    founders = result.scalars().all()

    positions = []
    total_pool = Decimal("0.00")

    for f in founders:
        cap_acc = (await db.execute(select(Account).where(Account.id == f.capital_account_id))).scalar_one_or_none()
        draw_acc = (await db.execute(select(Account).where(Account.id == f.drawings_account_id))).scalar_one_or_none()

        cap_bal = cap_acc.current_balance if cap_acc else Decimal("0.00")
        draw_bal = draw_acc.current_balance if draw_acc else Decimal("0.00")

        # Direct founder contributions
        contrib_query = select(func.sum(FounderContribution.amount)).where(FounderContribution.founder_id == f.id)
        contrib_res = (await db.execute(contrib_query)).scalar() or Decimal("0.00")
        total_contributed = (cap_bal + contrib_res).quantize(Decimal("0.01"))

        # Founder withdrawals / drawings
        withdr_query = select(func.sum(FounderWithdrawal.amount)).where(FounderWithdrawal.founder_id == f.id)
        withdr_res = (await db.execute(withdr_query)).scalar() or Decimal("0.00")
        total_withdrawals = (draw_bal + withdr_res).quantize(Decimal("0.01"))

        # Personal expenses paid on behalf of the company
        exp_query = select(func.sum(FounderPersonalExpense.amount)).where(
            FounderPersonalExpense.founder_id == f.id,
            FounderPersonalExpense.status != ExpenseClaimStatus.REJECTED.value,
        )
        expenses_paid = (await db.execute(exp_query)).scalar() or Decimal("0.00")

        # Customer payments collected by this founder (cash held)
        cust_pay_query = select(func.sum(CustomerPaymentReceipt.amount)).where(
            CustomerPaymentReceipt.collected_by_founder_id == f.id
        )
        customer_payments = (await db.execute(cust_pay_query)).scalar() or Decimal("0.00")

        # Reimbursements received
        reimb_query = select(func.sum(FounderPersonalExpense.amount)).where(
            FounderPersonalExpense.founder_id == f.id,
            FounderPersonalExpense.status == ExpenseClaimStatus.REIMBURSED.value,
        )
        reimbursements = (await db.execute(reimb_query)).scalar() or Decimal("0.00")

        # Inter-founder settlements
        settle_paid_query = select(func.sum(FounderSettlement.amount)).where(
            FounderSettlement.from_founder_id == f.id,
            FounderSettlement.status == FounderSettlementStatus.CONFIRMED.value,
        )
        settle_paid = (await db.execute(settle_paid_query)).scalar() or Decimal("0.00")

        settle_recv_query = select(func.sum(FounderSettlement.amount)).where(
            FounderSettlement.to_founder_id == f.id,
            FounderSettlement.status == FounderSettlementStatus.CONFIRMED.value,
        )
        settle_recv = (await db.execute(settle_recv_query)).scalar() or Decimal("0.00")

        # Net funds supplied into the business pool
        net_invested = (
            (total_contributed + expenses_paid + settle_paid)
            - (total_withdrawals + reimbursements + customer_payments + settle_recv)
        ).quantize(Decimal("0.01"))

        total_pool += net_invested

        positions.append({
            "founder": f,
            "capital": total_contributed,
            "expenses": expenses_paid,
            "customer_payments": customer_payments,
            "drawings": total_withdrawals,
            "reimbursements": reimbursements,
            "settle_paid": settle_paid,
            "settle_recv": settle_recv,
            "net_invested": net_invested,
        })

    founder_count = len(founders) or 4
    fair_share = (total_pool / Decimal(str(founder_count))).quantize(Decimal("0.01"))

    raw_positions = []
    for item in positions:
        f = item["founder"]
        net_invested = item["net_invested"]
        net_bal = (net_invested - fair_share).quantize(Decimal("0.01"))

        if net_bal > Decimal("0.01"):
            status_str = "TO_RECEIVE"
            status_lbl = f"To receive LKR {net_bal:,.2f}"
            to_recv = net_bal
            to_pay = Decimal("0.00")
        elif net_bal < Decimal("-0.01"):
            status_str = "TO_PAY"
            abs_bal = abs(net_bal)
            status_lbl = f"To pay LKR {abs_bal:,.2f}"
            to_recv = Decimal("0.00")
            to_pay = abs_bal
        else:
            status_str = "SETTLED"
            status_lbl = "Settled (0.00 LKR)"
            to_recv = Decimal("0.00")
            to_pay = Decimal("0.00")

        raw_positions.append({
            "founder": f,
            "item": item,
            "net_bal": net_bal,
            "status_str": status_str,
            "status_lbl": status_lbl,
            "to_recv": to_recv,
            "to_pay": to_pay,
        })

    # Direct inter-founder debt settlement
    debtors = sorted(
        [[rp["founder"].id, rp["founder"].display_name, rp["to_pay"]] for rp in raw_positions if rp["to_pay"] > Decimal("0.01")],
        key=lambda x: x[2],
        reverse=True,
    )
    creditors = sorted(
        [[rp["founder"].id, rp["founder"].display_name, rp["to_recv"]] for rp in raw_positions if rp["to_recv"] > Decimal("0.01")],
        key=lambda x: x[2],
        reverse=True,
    )

    transfers = []
    d = 0
    c = 0
    while d < len(debtors) and c < len(creditors):
        debtor_id, debtor_name, debt_amt = debtors[d]
        creditor_id, creditor_name, cred_amt = creditors[c]

        settle_amt = min(debt_amt, cred_amt).quantize(Decimal("0.01"))
        if settle_amt > Decimal("0.00"):
            transfers.append(
                SettlementTransfer(
                    from_founder_id=debtor_id,
                    from_founder_name=debtor_name,
                    to_founder_id=creditor_id,
                    to_founder_name=creditor_name,
                    amount_lkr=settle_amt,
                    description=f"{debtor_name} pays {creditor_name} LKR {settle_amt:,.2f}",
                )
            )

        debtors[d][2] -= settle_amt
        creditors[c][2] -= settle_amt

        if debtors[d][2] <= Decimal("0.01"):
            d += 1
        if creditors[c][2] <= Decimal("0.01"):
            c += 1

    computed_positions = []
    for rp in raw_positions:
        f = rp["founder"]
        item = rp["item"]
        owed_to_others = sum((t.amount_lkr for t in transfers if t.from_founder_id == f.id), Decimal("0.00"))
        owed_by_others = sum((t.amount_lkr for t in transfers if t.to_founder_id == f.id), Decimal("0.00"))

        computed_positions.append(
            FounderSettlementPosition(
                founder_id=f.id,
                user_id=f.user_id,
                display_name=f.display_name,
                ownership_percentage=f.ownership_percentage,
                total_contributed_lkr=item["capital"],
                personal_expenses_paid_lkr=item["expenses"],
                customer_payments_received_lkr=item["customer_payments"],
                withdrawals_lkr=item["drawings"],
                reimbursements_received_lkr=item["reimbursements"],
                settlements_paid_lkr=item["settle_paid"],
                settlements_received_lkr=item["settle_recv"],
                amounts_owed_to_others_lkr=owed_to_others,
                amounts_owed_by_others_lkr=owed_by_others,
                total_net_invested_lkr=item["net_invested"],
                fair_share_lkr=fair_share,
                net_balance_lkr=rp["net_bal"],
                current_net_position_lkr=rp["net_bal"],
                status=rp["status_str"],
                status_label=rp["status_lbl"],
                amount_to_receive_lkr=rp["to_recv"],
                amount_to_pay_lkr=rp["to_pay"],
            )
        )

    # Fetch settlement history
    settle_rows = (
        await db.execute(
            select(FounderSettlement)
            .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
            .order_by(desc(FounderSettlement.created_at))
        )
    ).scalars().all()

    history = [
        FounderSettlementRecord(
            id=s.id,
            settlement_number=s.settlement_number,
            from_founder_id=s.from_founder_id,
            from_founder_name=s.from_founder.display_name if s.from_founder else "Unknown",
            to_founder_id=s.to_founder_id,
            to_founder_name=s.to_founder.display_name if s.to_founder else "Unknown",
            amount_lkr=s.amount,
            settlement_date=s.settlement_date,
            description=s.description,
            status=s.status,
            recorded_by_name=None,
            confirmed_by_name=None,
            confirmed_at=s.confirmed_at,
            created_at=s.created_at,
        )
        for s in settle_rows
    ]

    return FounderFinancialOverview(
        total_pool_invested_lkr=total_pool,
        fair_share_per_founder_lkr=fair_share,
        positions=computed_positions,
        simplified_settlement_transfers=transfers,
        settlements_history=history,
        total_group_expenditure_lkr=total_pool,
        per_founder_fair_share_lkr=fair_share,
        transfers=transfers,
    )


compute_splitwise_overview = compute_founder_financial_overview


@router.get("/overview", response_model=FounderFinancialOverview)
@router.get("/settlements", response_model=FounderFinancialOverview)
async def get_founder_financial_overview(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """
    Overview showing each founder's net financial position, contributions, personal expenses,
    customer collections, withdrawals, inter-founder settlements, and direct transfers.
    """
    return await compute_founder_financial_overview(db)


@router.get("/my-financial-position", response_model=FounderSettlementPosition)
@router.get("/my-settlement", response_model=FounderSettlementPosition)
async def get_my_financial_position(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Get the currently authenticated founder's individual financial position."""
    overview = await compute_founder_financial_overview(db)
    my_pos = next((p for p in overview.positions if p.user_id == current_user.id), None)
    if not my_pos:
        my_pos = next((p for p in overview.positions if p.display_name.lower() in current_user.email.lower()), None)
    if not my_pos:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Founder profile not linked to current user account.",
        )
    return my_pos


@router.get("/settlements/history", response_model=List[FounderSettlementRecord])
async def get_settlements_history(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """List all inter-founder settlement transfers."""
    settle_rows = (
        await db.execute(
            select(FounderSettlement)
            .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
            .order_by(desc(FounderSettlement.created_at))
        )
    ).scalars().all()

    return [
        FounderSettlementRecord(
            id=s.id,
            settlement_number=s.settlement_number,
            from_founder_id=s.from_founder_id,
            from_founder_name=s.from_founder.display_name if s.from_founder else "Unknown",
            to_founder_id=s.to_founder_id,
            to_founder_name=s.to_founder.display_name if s.to_founder else "Unknown",
            amount_lkr=s.amount,
            settlement_date=s.settlement_date,
            description=s.description,
            status=s.status,
            recorded_by_name=None,
            confirmed_by_name=None,
            confirmed_at=s.confirmed_at,
            created_at=s.created_at,
        )
        for s in settle_rows
    ]


@router.post("/settlements", response_model=FounderSettlementRecord, status_code=status.HTTP_201_CREATED)
async def record_founder_settlement(
    payload: CreateSettlementRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Record an inter-founder settlement payment between two founders.
    Can be recorded or confirmed by either founder involved.
    """
    from_founder_id = payload.from_founder_id
    if not from_founder_id:
        f_res = await db.execute(select(Founder).where(Founder.user_id == current_user.id))
        founder = f_res.scalar_one_or_none()
        if founder:
            from_founder_id = founder.id
        else:
            first_founder = (await db.execute(select(Founder))).scalars().first()
            if not first_founder:
                raise HTTPException(status_code=400, detail="No founders registered.")
            from_founder_id = first_founder.id

    if from_founder_id == payload.to_founder_id:
        raise HTTPException(status_code=400, detail="Cannot record settlement between the same founder.")

    settlement_number = f"FSET-{date.today().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    status_val = FounderSettlementStatus.CONFIRMED.value if payload.confirmed else FounderSettlementStatus.PENDING.value
    confirmed_at_val = datetime.now(timezone.utc) if payload.confirmed else None

    settlement = FounderSettlement(
        settlement_number=settlement_number,
        from_founder_id=from_founder_id,
        to_founder_id=payload.to_founder_id,
        amount=payload.amount_lkr,
        settlement_date=payload.settlement_date or date.today(),
        description=payload.description,
        status=status_val,
        recorded_by_id=current_user.id,
        confirmed_by_id=current_user.id if payload.confirmed else None,
        confirmed_at=confirmed_at_val,
    )
    db.add(settlement)
    await db.commit()
    await db.refresh(settlement)

    from_founder = (await db.execute(select(Founder).where(Founder.id == from_founder_id))).scalar_one_or_none()
    to_founder = (await db.execute(select(Founder).where(Founder.id == payload.to_founder_id))).scalar_one_or_none()

    return FounderSettlementRecord(
        id=settlement.id,
        settlement_number=settlement.settlement_number,
        from_founder_id=settlement.from_founder_id,
        from_founder_name=from_founder.display_name if from_founder else "Unknown",
        to_founder_id=settlement.to_founder_id,
        to_founder_name=to_founder.display_name if to_founder else "Unknown",
        amount_lkr=settlement.amount,
        settlement_date=settlement.settlement_date,
        description=settlement.description,
        status=settlement.status,
        recorded_by_name=current_user.full_name,
        confirmed_by_name=current_user.full_name if payload.confirmed else None,
        confirmed_at=settlement.confirmed_at,
        created_at=settlement.created_at,
    )


@router.post("/settlements/{settlement_id}/confirm", response_model=FounderSettlementRecord)
async def confirm_founder_settlement(
    settlement_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Confirm a pending inter-founder settlement payment."""
    settlement = (
        await db.execute(
            select(FounderSettlement)
            .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
            .where(FounderSettlement.id == settlement_id)
        )
    ).scalar_one_or_none()
    if not settlement:
        raise HTTPException(status_code=404, detail="Settlement not found.")

    settlement.status = FounderSettlementStatus.CONFIRMED.value
    settlement.confirmed_by_id = current_user.id
    settlement.confirmed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(settlement)

    return FounderSettlementRecord(
        id=settlement.id,
        settlement_number=settlement.settlement_number,
        from_founder_id=settlement.from_founder_id,
        from_founder_name=settlement.from_founder.display_name if settlement.from_founder else "Unknown",
        to_founder_id=settlement.to_founder_id,
        to_founder_name=settlement.to_founder.display_name if settlement.to_founder else "Unknown",
        amount_lkr=settlement.amount,
        settlement_date=settlement.settlement_date,
        description=settlement.description,
        status=settlement.status,
        recorded_by_name=None,
        confirmed_by_name=current_user.full_name,
        confirmed_at=settlement.confirmed_at,
        created_at=settlement.created_at,
    )


@router.post("/contributions", status_code=status.HTTP_201_CREATED)
async def record_founder_contribution(
    payload: CreateContributionRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Record a capital contribution by a founder."""
    founder_id = payload.founder_id
    if not founder_id:
        f_res = await db.execute(select(Founder).where(Founder.user_id == current_user.id))
        founder = f_res.scalar_one_or_none()
        if founder:
            founder_id = founder.id
        else:
            first_founder = (await db.execute(select(Founder))).scalars().first()
            if not first_founder:
                raise HTTPException(status_code=400, detail="No founders registered.")
            founder_id = first_founder.id

    contrib_number = f"FCON-{date.today().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    contribution = FounderContribution(
        contribution_number=contrib_number,
        founder_id=founder_id,
        amount=payload.amount_lkr,
        contribution_date=payload.contribution_date or date.today(),
        description=payload.description,
    )
    db.add(contribution)
    await db.commit()
    await db.refresh(contribution)
    return {"message": "Founder contribution recorded successfully", "id": contribution.id, "amount_lkr": contribution.amount}


@router.post("/withdrawals", status_code=status.HTTP_201_CREATED)
async def record_founder_withdrawal(
    payload: CreateWithdrawalRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Record a drawing / withdrawal by a founder."""
    founder_id = payload.founder_id
    if not founder_id:
        f_res = await db.execute(select(Founder).where(Founder.user_id == current_user.id))
        founder = f_res.scalar_one_or_none()
        if founder:
            founder_id = founder.id
        else:
            first_founder = (await db.execute(select(Founder))).scalars().first()
            if not first_founder:
                raise HTTPException(status_code=400, detail="No founders registered.")
            founder_id = first_founder.id

    withdr_number = f"FWTH-{date.today().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    withdrawal = FounderWithdrawal(
        withdrawal_number=withdr_number,
        founder_id=founder_id,
        amount=payload.amount_lkr,
        withdrawal_date=payload.withdrawal_date or date.today(),
        description=payload.description,
    )
    db.add(withdrawal)
    await db.commit()
    await db.refresh(withdrawal)
    return {"message": "Founder withdrawal recorded successfully", "id": withdrawal.id, "amount_lkr": withdrawal.amount}

    my_pos = next((p for p in overview.positions if p.user_id == current_user.id), None)
    if not my_pos:
        # If logged in as admin or founder by email
        my_pos = next((p for p in overview.positions if p.display_name.lower() in current_user.email.lower()), None)
    if not my_pos:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Founder profile not linked to current user account.",
        )
    return my_pos


@router.get("", response_model=List[FounderSummary])
async def list_founders(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """
    List the 4 partners (Janitha, Lalitha, Thakshila, Melanka)
    with their live Capital balance, Drawings, and Reimbursement liabilities.
    """
    founders_query = select(Founder).order_by(Founder.created_at)
    result = await db.execute(founders_query)
    founders = result.scalars().all()

    summaries = []
    for f in founders:
        # Load account balances
        cap_acc = (await db.execute(select(Account).where(Account.id == f.capital_account_id))).scalar_one_or_none()
        draw_acc = (await db.execute(select(Account).where(Account.id == f.drawings_account_id))).scalar_one_or_none()
        due_acc = (await db.execute(select(Account).where(Account.id == f.payable_account_id))).scalar_one_or_none()

        summaries.append(
            FounderSummary(
                id=f.id,
                user_id=f.user_id,
                display_name=f.display_name,
                ownership_percentage=f.ownership_percentage,
                profit_share_percentage=f.profit_share_percentage,
                capital_balance=cap_acc.current_balance if cap_acc else Decimal("0.00"),
                drawings_balance=draw_acc.current_balance if draw_acc else Decimal("0.00"),
                amount_due_reimbursement=due_acc.current_balance if due_acc else Decimal("0.00"),
            )
        )
    return summaries


@router.get("/expenses", response_model=List[PersonalExpenseClaimResponse])
async def list_personal_expense_claims(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """List out-of-pocket expense claims submitted by partners."""
    query = (
        select(FounderPersonalExpense)
        .options(selectinload(FounderPersonalExpense.founder))
        .order_by(desc(FounderPersonalExpense.created_at))
    )
    result = await db.execute(query)
    claims = result.scalars().all()

    response = []
    for c in claims:
        category_acc = (await db.execute(select(Account).where(Account.id == c.category_account_id))).scalar_one_or_none()
        response.append(
            PersonalExpenseClaimResponse(
                id=c.id,
                expense_number=c.expense_number,
                founder_id=c.founder_id,
                founder_name=c.founder.display_name if c.founder else "Unknown",
                vendor=c.vendor,
                category_account_id=c.category_account_id,
                category_account_name=category_acc.name if category_acc else None,
                amount=c.amount,
                description=c.description,
                receipt_file_path=c.receipt_file_path,
                status=c.status,
                purchase_date=c.purchase_date,
                created_at=c.created_at,
            )
        )
    return response


@router.post("/expenses", response_model=PersonalExpenseClaimResponse, status_code=status.HTTP_201_CREATED)
async def submit_personal_expense_claim(
    payload: PersonalExpenseClaimCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Partner submits a personal out-of-pocket expense paid from personal funds."""
    # Find founder profile for current user
    founder_res = await db.execute(select(Founder).where(Founder.user_id == current_user.id))
    founder = founder_res.scalar_one_or_none()

    if not founder:
        # If super admin without founder profile, pick first founder for testing
        first_founder = (await db.execute(select(Founder))).scalars().first()
        if not first_founder:
            raise DomainException("No founder profile associated with this account.")
        founder = first_founder

    expense_number = f"FEXP-{date.today().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"

    claim = FounderPersonalExpense(
        expense_number=expense_number,
        founder_id=founder.id,
        purchase_date=payload.purchase_date or date.today(),
        vendor=payload.vendor,
        category_account_id=payload.category_account_id,
        amount=payload.amount,
        description=payload.description,
        status=ExpenseClaimStatus.SUBMITTED.value,
    )
    db.add(claim)
    await db.commit()
    await db.refresh(claim)

    category_acc = (await db.execute(select(Account).where(Account.id == claim.category_account_id))).scalar_one_or_none()

    return PersonalExpenseClaimResponse(
        id=claim.id,
        expense_number=claim.expense_number,
        founder_id=claim.founder_id,
        founder_name=founder.display_name,
        vendor=claim.vendor,
        category_account_id=claim.category_account_id,
        category_account_name=category_acc.name if category_acc else None,
        amount=claim.amount,
        description=claim.description,
        receipt_file_path=claim.receipt_file_path,
        status=claim.status,
        purchase_date=claim.purchase_date,
        created_at=claim.created_at,
    )


@router.post("/expenses/{claim_id}/approve", response_model=PersonalExpenseClaimResponse)
async def approve_personal_expense_claim(
    claim_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Approve an out-of-pocket expense claim.
    Posts double-entry:
    - DEBIT: Expense / Inventory Asset
    - CREDIT: Due to Partner (Current Liability)
    """
    claim_res = await db.execute(
        select(FounderPersonalExpense)
        .options(selectinload(FounderPersonalExpense.founder))
        .where(FounderPersonalExpense.id == claim_id)
    )
    claim = claim_res.scalar_one_or_none()
    if not claim:
        raise EntityNotFoundError("FounderPersonalExpense", claim_id)

    if claim.status != ExpenseClaimStatus.SUBMITTED.value:
        raise DomainException(f"Cannot approve claim in '{claim.status}' state.")

    founder = claim.founder
    entry_number = f"JE-FEXP-{claim.expense_number}"
    description = f"Partner Expense Approval ({founder.display_name}): {claim.description}"

    lines = [
        {
            "account_id": claim.category_account_id,
            "debit": claim.amount,
            "credit": Decimal("0.00"),
            "memo": f"Purchase from {claim.vendor} by {founder.display_name}",
        },
        {
            "account_id": founder.payable_account_id,  # Due to Partner
            "debit": Decimal("0.00"),
            "credit": claim.amount,
            "memo": f"Reimbursement payable to {founder.display_name} for {claim.expense_number}",
            "partner_id": founder.id,
        },
    ]

    entry = await LedgerService.post_journal_entry(
        db=db,
        entry_number=entry_number,
        description=description,
        lines_data=lines,
        source_document=claim.expense_number,
        posted_by_id=current_user.id,
    )

    claim.status = ExpenseClaimStatus.APPROVED.value
    claim.approved_by_id = current_user.id
    claim.approved_at = datetime.now(timezone.utc)
    claim.journal_entry_id = entry.id
    await db.commit()
    await db.refresh(claim)

    category_acc = (await db.execute(select(Account).where(Account.id == claim.category_account_id))).scalar_one_or_none()

    return PersonalExpenseClaimResponse(
        id=claim.id,
        expense_number=claim.expense_number,
        founder_id=claim.founder_id,
        founder_name=founder.display_name,
        vendor=claim.vendor,
        category_account_id=claim.category_account_id,
        category_account_name=category_acc.name if category_acc else None,
        amount=claim.amount,
        description=claim.description,
        receipt_file_path=claim.receipt_file_path,
        status=claim.status,
        purchase_date=claim.purchase_date,
        created_at=claim.created_at,
    )


@router.post("/expenses/{claim_id}/reimburse", response_model=PersonalExpenseClaimResponse)
async def reimburse_personal_expense_claim(
    claim_id: str,
    payload: ReimbursePaymentRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Reimburse partner for approved out-of-pocket claim via company bank transfer.
    Posts double-entry:
    - DEBIT: Due to Partner (Liability reduced to 0)
    - CREDIT: Company Bank Account
    """
    claim_res = await db.execute(
        select(FounderPersonalExpense)
        .options(selectinload(FounderPersonalExpense.founder))
        .where(FounderPersonalExpense.id == claim_id)
    )
    claim = claim_res.scalar_one_or_none()
    if not claim:
        raise EntityNotFoundError("FounderPersonalExpense", claim_id)

    if claim.status != ExpenseClaimStatus.APPROVED.value:
        raise DomainException(f"Cannot reimburse claim in '{claim.status}' state. It must be APPROVED first.")

    founder = claim.founder
    entry_number = f"JE-REIMB-{claim.expense_number}"
    description = f"Bank Reimbursement to {founder.display_name} for {claim.expense_number}"

    lines = [
        {
            "account_id": founder.payable_account_id,  # Due to Partner
            "debit": claim.amount,
            "credit": Decimal("0.00"),
            "memo": f"Settlement of {claim.expense_number} to {founder.display_name}",
            "partner_id": founder.id,
        },
        {
            "account_id": payload.payment_account_id,  # Company Bank
            "debit": Decimal("0.00"),
            "credit": claim.amount,
            "memo": f"Disbursement from Bank (Ref: {payload.reference_number or 'N/A'})",
        },
    ]

    await LedgerService.post_journal_entry(
        db=db,
        entry_number=entry_number,
        description=description,
        lines_data=lines,
        source_document=f"REIMBURSE:{claim.expense_number}",
        posted_by_id=current_user.id,
    )

    claim.status = ExpenseClaimStatus.REIMBURSED.value
    await db.commit()
    await db.refresh(claim)

    category_acc = (await db.execute(select(Account).where(Account.id == claim.category_account_id))).scalar_one_or_none()

    return PersonalExpenseClaimResponse(
        id=claim.id,
        expense_number=claim.expense_number,
        founder_id=claim.founder_id,
        founder_name=founder.display_name,
        vendor=claim.vendor,
        category_account_id=claim.category_account_id,
        category_account_name=category_acc.name if category_acc else None,
        amount=claim.amount,
        description=claim.description,
        receipt_file_path=claim.receipt_file_path,
        status=claim.status,
        purchase_date=claim.purchase_date,
        created_at=claim.created_at,
    )

