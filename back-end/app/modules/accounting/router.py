"""Accounting & General Ledger API Router."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.modules.auth.models import User, UserRole
from app.modules.accounting.models import Account, JournalEntry, JournalEntryLine
from app.modules.accounting.schemas import (
    AccountResponse,
    JournalEntryResponse,
    JournalLineResponse,
    QuickCompanyExpenseRequest,
    ReversalRequest,
    IncomeExpenseBreakdown,
    IncomeExpensesResponse,
)
from app.modules.founders.models import (
    CustomerPaymentReceipt,
    DirectExpense,
    Founder,
    FounderPersonalExpense,
    SharedEventKind,
)
from app.modules.founders.posting_service import post_shared_event, today_colombo
from app.modules.accounting.ledger_service import LedgerService

router = APIRouter(prefix="/accounting", tags=["Accounting & General Ledger"])


@router.get("/accounts", response_model=List[AccountResponse])
async def list_chart_of_accounts(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """List all accounts in the Chart of Accounts with live balances in LKR."""
    query = select(Account).order_by(Account.code)
    result = await db.execute(query)
    accounts = result.scalars().all()
    return [AccountResponse.model_validate(a) for a in accounts]


@router.get("/journal", response_model=List[JournalEntryResponse])
async def list_journal_entries(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
    limit: int = Query(50, ge=1, le=200),
):
    """List General Journal entries with lines ordered by most recent."""
    query = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalEntryLine.account))
        .order_by(desc(JournalEntry.created_at))
        .limit(limit)
    )
    result = await db.execute(query)
    entries = result.scalars().all()

    response = []
    for entry in entries:
        lines = [
            JournalLineResponse(
                id=line.id,
                account_id=line.account_id,
                account_code=line.account.code if line.account else None,
                account_name=line.account.name if line.account else None,
                debit=line.debit,
                credit=line.credit,
                memo=line.memo,
            )
            for line in entry.lines
        ]
        response.append(
            JournalEntryResponse(
                id=entry.id,
                entry_number=entry.entry_number,
                entry_date=entry.entry_date,
                description=entry.description,
                status=entry.status,
                source_document=entry.source_document,
                lines=lines,
                created_at=entry.created_at,
            )
        )
    return response


@router.post("/expenses/quick", response_model=JournalEntryResponse, status_code=status.HTTP_201_CREATED)
async def record_quick_company_expense(
    payload: QuickCompanyExpenseRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """
    Record an ongoing business expense immediately (D8).
    Requires paid_by_founder_id and atomically creates:
      - DirectExpense source row
      - EXPENSE SharedEvent + balanced entries
      - Double-entry JE: DR expense/inventory account, CR Current(payer)
    """
    payer = (
        await db.execute(select(Founder).where(Founder.id == payload.paid_by_founder_id))
    ).scalar_one_or_none()
    if not payer:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="paid_by_founder_id does not match an existing founder.",
        )

    expense_acc = (
        await db.execute(select(Account).where(Account.id == payload.expense_account_id))
    ).scalar_one_or_none()
    if not expense_acc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="expense_account_id does not match an existing account.",
        )

    occurred_on = payload.occurred_on or today_colombo()
    expense_number = f"DIR-{occurred_on.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    entry_number = f"JE-EXP-{occurred_on.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    description = f"Expense to {payload.vendor}: {payload.description}"

    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=expense_number,
        paid_by_founder_id=payer.id,
        expense_account_id=expense_acc.id,
        amount=payload.amount,
        vendor=payload.vendor,
        description=payload.description,
        receipt_reference=payload.receipt_reference,
        occurred_on=occurred_on,
        split_method=payload.split_method,
        split_inputs=payload.split_inputs,
        created_by_id=current_user.id,
    )
    db.add(direct)
    await db.flush()

    event = await post_shared_event(
        db,
        kind=SharedEventKind.EXPENSE.value,
        amount=payload.amount,
        actor_founder_id=payer.id,
        ledger_account_id=expense_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description=description,
        occurred_on=occurred_on,
        split_method=payload.split_method,
        split_inputs=payload.split_inputs,
        created_by=current_user.id,
        source_document=f"DIRECT-EXPENSE:{payload.vendor}",
        journal_entry_number=entry_number,
    )
    await db.commit()

    # Reload with lines
    query = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalEntryLine.account))
        .where(JournalEntry.id == event.journal_entry_id)
    )
    res = await db.execute(query)
    saved_entry = res.scalar_one()

    lines_res = [
        JournalLineResponse(
            id=line.id,
            account_id=line.account_id,
            account_code=line.account.code if line.account else None,
            account_name=line.account.name if line.account else None,
            debit=line.debit,
            credit=line.credit,
            memo=line.memo,
        )
        for line in saved_entry.lines
    ]

    return JournalEntryResponse(
        id=saved_entry.id,
        entry_number=saved_entry.entry_number,
        entry_date=saved_entry.entry_date,
        description=saved_entry.description,
        status=saved_entry.status,
        source_document=saved_entry.source_document,
        lines=lines_res,
        created_at=saved_entry.created_at,
    )


@router.post("/journal/{entry_id}/reverse", response_model=JournalEntryResponse)
async def reverse_journal_entry(
    entry_id: str,
    payload: ReversalRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.ACCOUNTANT))],
):
    """Create an audited compensatory reversal for an erroneous journal entry."""
    reversal_number = f"JE-REV-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    reversal = await LedgerService.create_reversal_entry(
        db=db,
        original_entry_id=entry_id,
        reversal_entry_number=reversal_number,
        reason=payload.reason,
        reversed_by_user_id=current_user.id,
    )
    await db.commit()

    query = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines).selectinload(JournalEntryLine.account))
        .where(JournalEntry.id == reversal.id)
    )
    res = await db.execute(query)
    saved_entry = res.scalar_one()

    lines_res = [
        JournalLineResponse(
            id=line.id,
            account_id=line.account_id,
            account_code=line.account.code if line.account else None,
            account_name=line.account.name if line.account else None,
            debit=line.debit,
            credit=line.credit,
            memo=line.memo,
        )
        for line in saved_entry.lines
    ]

    return JournalEntryResponse(
        id=saved_entry.id,
        entry_number=saved_entry.entry_number,
        entry_date=saved_entry.entry_date,
        description=saved_entry.description,
        status=saved_entry.status,
        source_document=saved_entry.source_document,
        lines=lines_res,
        created_at=saved_entry.created_at,
    )


@router.get("/income-expenses", response_model=IncomeExpensesResponse)
async def get_income_expenses_summary(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
    period: str = Query("monthly", pattern="^(daily|weekly|monthly|custom)$"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
):
    """
    Period-based summary of business income and expenses (Daily, Weekly, Monthly, Custom).
    - Customer payment receipts (cash collected) represent realized business income without double-counting.
    - Personal expenses paid by founders on behalf of the business + direct expenses represent business expenses.
    - Inter-founder settlements are explicitly transfers, NOT business income or expenses.
    """
    today = date.today()
    if period == "daily":
        calc_start = today
        calc_end = today
    elif period == "weekly":
        calc_start = today - timedelta(days=7)
        calc_end = today
    elif period == "monthly":
        calc_start = today.replace(day=1)
        calc_end = today
    else:  # custom
        calc_start = start_date or (today - timedelta(days=30))
        calc_end = end_date or today

    start_dt = datetime.combine(calc_start, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(calc_end, datetime.max.time(), tzinfo=timezone.utc)

    # 1. Total Income from customer payments
    inc_query = (
        select(CustomerPaymentReceipt.payment_method, func.sum(CustomerPaymentReceipt.amount))
        .where(
            CustomerPaymentReceipt.payment_date >= start_dt,
            CustomerPaymentReceipt.payment_date <= end_dt,
        )
        .group_by(CustomerPaymentReceipt.payment_method)
    )
    inc_rows = (await db.execute(inc_query)).all()
    income_breakdown = [
        IncomeExpenseBreakdown(category=row[0] or "Customer Payments", amount_lkr=row[1] or Decimal("0.00"))
        for row in inc_rows
    ]
    total_income = sum((item.amount_lkr for item in income_breakdown), Decimal("0.00"))

    # 2. Total Expenses
    # A. Founder personal expenses paid for company
    fexp_query = (
        select(Account.name, func.sum(FounderPersonalExpense.amount))
        .join(Account, FounderPersonalExpense.category_account_id == Account.id, isouter=True)
        .where(
            FounderPersonalExpense.purchase_date >= calc_start,
            FounderPersonalExpense.purchase_date <= calc_end,
            FounderPersonalExpense.status != "REJECTED",
        )
        .group_by(Account.name)
    )
    fexp_rows = (await db.execute(fexp_query)).all()
    expense_breakdown = [
        IncomeExpenseBreakdown(category=row[0] or "Operating Expense", amount_lkr=row[1] or Decimal("0.00"))
        for row in fexp_rows
    ]

    # B. Direct company expenses from posted journal entries not coming from founder claims
    dir_query = (
        select(Account.name, func.sum(JournalEntryLine.debit))
        .join(JournalEntry, JournalEntryLine.journal_entry_id == JournalEntry.id)
        .join(Account, JournalEntryLine.account_id == Account.id)
        .where(
            JournalEntry.entry_date >= calc_start,
            JournalEntry.entry_date <= calc_end,
            JournalEntry.status == "POSTED",
            Account.classification == "EXPENSE",
            JournalEntry.source_document.like("DIRECT-EXPENSE:%"),
        )
        .group_by(Account.name)
    )
    dir_rows = (await db.execute(dir_query)).all()
    for row in dir_rows:
        cat_name = row[0] or "Direct Expense"
        amt = row[1] or Decimal("0.00")
        existing = next((b for b in expense_breakdown if b.category == cat_name), None)
        if existing:
            existing.amount_lkr += amt
        else:
            expense_breakdown.append(IncomeExpenseBreakdown(category=cat_name, amount_lkr=amt))

    total_expenses = sum((item.amount_lkr for item in expense_breakdown), Decimal("0.00"))
    net_amount = (total_income - total_expenses).quantize(Decimal("0.01"))

    return IncomeExpensesResponse(
        period=period,
        start_date=calc_start,
        end_date=calc_end,
        total_income_lkr=total_income.quantize(Decimal("0.01")),
        total_expenses_lkr=total_expenses.quantize(Decimal("0.01")),
        net_amount_lkr=net_amount,
        income_breakdown=income_breakdown,
        expense_breakdown=expense_breakdown,
    )


