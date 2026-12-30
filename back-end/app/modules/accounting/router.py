"""Accounting & General Ledger API Router."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.modules.auth.models import User, UserRole
from app.modules.accounting.models import Account, JournalEntry, JournalEntryLine
from app.config import settings
from app.modules.accounting.schemas import (
    AccountResponse,
    JournalEntryResponse,
    JournalLineResponse,
    QuickCompanyExpenseRequest,
    ReversalRequest,
    IncomeExpenseBreakdown,
    IncomeExpensesResponse,
    ReconciliationFounderRow,
    ReconciliationResponse,
    ResetTransactionsRequest,
    ResetTransactionsResponse,
    TransactionBackupItem,
)
from app.modules.accounting.reset_service import (
    backup_and_reset_transactions,
    list_transaction_backups,
    resolve_backup_file,
)
from app.modules.founders.models import (
    CustomerPaymentReceipt,
    DirectExpense,
    Founder,
    FounderPersonalExpense,
    SharedEvent,
    SharedEventEntry,
    SharedEventKind,
)
from app.modules.founders.posting_service import (
    from_cents,
    get_founder_balances_cents,
    post_shared_event,
    reverse_shared_event,
    today_colombo,
)
from app.modules.founders.split_engine import to_cents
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


@router.post("/expenses/direct/{expense_id}/void", status_code=status.HTTP_200_OK)
async def void_direct_company_expense(
    expense_id: str,
    payload: ReversalRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Void a direct company expense by posting a reversal SharedEvent and JE (reason required)."""
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A reason is required to void an expense.",
        )

    stmt = select(DirectExpense).where(DirectExpense.id == expense_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    direct = (await db.execute(stmt)).scalar_one_or_none()
    if not direct:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Direct expense not found.",
        )

    if direct.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Expense is already voided.",
        )

    event = (
        await db.execute(
            select(SharedEvent).where(
                SharedEvent.source_type == "DIRECT_EXPENSE",
                SharedEvent.source_id == direct.id,
                SharedEvent.reversal_of_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No posted shared event found for this expense.",
        )

    await reverse_shared_event(
        db,
        original_event_id=event.id,
        reason=reason,
        reversed_by=current_user.id,
    )

    direct.voided_at = datetime.now(timezone.utc)
    direct.voided_by = current_user.id
    direct.void_reason = reason
    await db.commit()

    return {
        "id": direct.id,
        "expense_number": direct.expense_number,
        "voided_at": direct.voided_at,
        "void_reason": direct.void_reason,
        "message": "Direct expense voided via reversal event.",
    }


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
    When USE_SHARED_EVENTS_LEDGER is enabled, computes strictly from shared_events on occurred_on
    in Asia/Colombo (TRANSFER events excluded; reversals dated on reversal day so past periods hold).
    """
    if settings.USE_SHARED_EVENTS_LEDGER:
        today = today_colombo()
        if period == "daily":
            calc_start = today
            calc_end = today
        elif period == "weekly":
            calc_start = today - timedelta(days=6)
            calc_end = today
        elif period == "monthly":
            calc_start = today.replace(day=1)
            calc_end = today
        else:  # custom
            calc_start = start_date or (today - timedelta(days=29))
            calc_end = end_date or today
            if calc_start > calc_end:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="start_date must be less than or equal to end_date.",
                )

        # Fetch INCOME & EXPENSE shared events in [calc_start, calc_end]
        events = list(
            (
                await db.execute(
                    select(SharedEvent).where(
                        SharedEvent.occurred_on >= calc_start,
                        SharedEvent.occurred_on <= calc_end,
                        SharedEvent.kind.in_([SharedEventKind.INCOME.value, SharedEventKind.EXPENSE.value]),
                    )
                )
            )
            .scalars()
            .all()
        )

        # Lookup payment methods for PAYMENT_RECEIPT events
        rcpt_ids = {ev.source_id for ev in events if ev.kind == SharedEventKind.INCOME.value and ev.source_type == "PAYMENT_RECEIPT"}
        rcpt_methods: dict[str, str] = {}
        if rcpt_ids:
            rows = (
                await db.execute(
                    select(CustomerPaymentReceipt.id, CustomerPaymentReceipt.payment_method).where(
                        CustomerPaymentReceipt.id.in_(rcpt_ids)
                    )
                )
            ).all()
            rcpt_methods = {rid: (pm or "Customer Payments") for rid, pm in rows}

        # Lookup category account names from linked JE lines (non-founder-current side)
        exp_je_ids = {ev.journal_entry_id for ev in events if ev.kind == SharedEventKind.EXPENSE.value}
        je_account_names: dict[str, str] = {}
        if exp_je_ids:
            j_rows = (
                await db.execute(
                    select(JournalEntryLine.journal_entry_id, Account.name, JournalEntryLine.partner_id)
                    .join(Account, JournalEntryLine.account_id == Account.id)
                    .where(JournalEntryLine.journal_entry_id.in_(exp_je_ids))
                )
            ).all()
            for jid, acc_name, partner_id in j_rows:
                if partner_id is None and jid not in je_account_names:
                    je_account_names[jid] = acc_name

        inc_buckets: dict[str, int] = {}
        exp_buckets: dict[str, int] = {}
        for ev in events:
            sign = -1 if ev.reversal_of_id is not None else 1
            amt_c = sign * to_cents(Decimal(str(ev.amount)))
            if ev.kind == SharedEventKind.INCOME.value:
                cat = rcpt_methods.get(ev.source_id, "Customer Payments")
                inc_buckets[cat] = inc_buckets.get(cat, 0) + amt_c
            else:
                cat = je_account_names.get(ev.journal_entry_id, "Operating Expense")
                exp_buckets[cat] = exp_buckets.get(cat, 0) + amt_c

        income_breakdown = [
            IncomeExpenseBreakdown(category=cat, amount_lkr=from_cents(val))
            for cat, val in sorted(inc_buckets.items())
            if val != 0
        ]
        expense_breakdown = [
            IncomeExpenseBreakdown(category=cat, amount_lkr=from_cents(val))
            for cat, val in sorted(exp_buckets.items())
            if val != 0
        ]
        total_inc_c = sum(inc_buckets.values())
        total_exp_c = sum(exp_buckets.values())

        return IncomeExpensesResponse(
            period=period,
            start_date=calc_start,
            end_date=calc_end,
            total_income_lkr=from_cents(total_inc_c),
            total_expenses_lkr=from_cents(total_exp_c),
            net_amount_lkr=from_cents(total_inc_c - total_exp_c),
            income_breakdown=income_breakdown,
            expense_breakdown=expense_breakdown,
        )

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


@router.get("/reconciliation", response_model=ReconciliationResponse)
async def get_reconciliation_check(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """Section 6 invariant check:
    For every founder: balance == Current(f) + income_share - expense_share (diff must be 0.00).
    Also verifies sum(balances) == 0.00 and sum(debits) == sum(credits).
    """
    founders = list(
        (await db.execute(select(Founder).order_by(Founder.created_at, Founder.id))).scalars().all()
    )
    bal_cents = await get_founder_balances_cents(db)

    # Sum share_amount per founder by kind
    share_rows = (
        await db.execute(
            select(
                SharedEventEntry.founder_id,
                SharedEvent.kind,
                func.coalesce(func.sum(SharedEventEntry.share_amount), Decimal("0.00")),
            )
            .join(SharedEvent, SharedEventEntry.event_id == SharedEvent.id)
            .group_by(SharedEventEntry.founder_id, SharedEvent.kind)
        )
    ).all()
    inc_shares: dict[str, Decimal] = {}
    exp_shares: dict[str, Decimal] = {}
    for fid, kind, total in share_rows:
        amt = Decimal(str(total)).quantize(Decimal("0.01"))
        if kind == SharedEventKind.INCOME.value:
            inc_shares[fid] = amt
        elif kind == SharedEventKind.EXPENSE.value:
            exp_shares[fid] = amt

    rows: list[ReconciliationFounderRow] = []
    all_zero_diff = True
    for f in founders:
        current_bal = (
            await db.execute(select(Account.current_balance).where(Account.id == f.payable_account_id))
        ).scalar_one_or_none() or Decimal("0.00")
        current_bal = Decimal(str(current_bal)).quantize(Decimal("0.01"))
        inc_s = inc_shares.get(f.id, Decimal("0.00"))
        exp_s = exp_shares.get(f.id, Decimal("0.00"))
        shared_bal = from_cents(bal_cents.get(f.id, 0))
        expected = (current_bal + inc_s - exp_s).quantize(Decimal("0.01"))
        diff = (shared_bal - expected).quantize(Decimal("0.01"))
        if diff != Decimal("0.00"):
            all_zero_diff = False
        rows.append(
            ReconciliationFounderRow(
                founder_id=f.id,
                display_name=f.display_name,
                shared_balance_lkr=shared_bal,
                current_account_lkr=current_bal,
                income_share_lkr=inc_s,
                expense_share_lkr=exp_s,
                expected_balance_lkr=expected,
                difference_lkr=diff,
            )
        )

    sum_bal = from_cents(sum(bal_cents.values()))
    dr, cr = (
        await db.execute(
            select(
                func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0.00")),
                func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0.00")),
            )
        )
    ).one()
    dr = Decimal(str(dr)).quantize(Decimal("0.01"))
    cr = Decimal(str(cr)).quantize(Decimal("0.01"))
    ledger_balanced = dr == cr
    is_reconciled = all_zero_diff and sum_bal == Decimal("0.00") and ledger_balanced

    return ReconciliationResponse(
        is_reconciled=is_reconciled,
        sum_balances_lkr=sum_bal,
        total_debits_lkr=dr,
        total_credits_lkr=cr,
        ledger_balanced=ledger_balanced,
        founders=rows,
    )


@router.get("/transactions/backups", response_model=List[TransactionBackupItem])
async def get_transaction_backups(
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """List pre-reset transaction backups (founders and super admins only)."""
    return [TransactionBackupItem(**item) for item in list_transaction_backups()]


@router.get("/transactions/backups/{filename}")
async def download_transaction_backup(
    filename: str,
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Download a specific pre-reset transaction backup archive."""
    path = resolve_backup_file(filename)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backup file not found.",
        )
    return FileResponse(
        path=path,
        media_type="application/gzip",
        filename=path.name,
    )


@router.post("/transactions/reset", response_model=ResetTransactionsResponse)
async def reset_all_transactions(
    payload: ResetTransactionsRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Create a verified compressed backup of all transaction tables, then clear all
    transactions, zero account balances, restart shared_events_seq (PostgreSQL), and
    optionally reset order payment statuses to UNPAID.
    """
    if payload.confirmation.strip().upper() != "RESET":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation must be 'RESET' to clear all transactions.",
        )

    try:
        result = await backup_and_reset_transactions(
            db,
            requested_by_id=current_user.id,
            requested_by_name=current_user.full_name,
            reset_order_payments=payload.reset_order_payments,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Backup & reset failed: {exc}",
        ) from exc

    return ResetTransactionsResponse(**result)



