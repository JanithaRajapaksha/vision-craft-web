"""Four-Founder / Partner API Router."""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.core.exceptions import DomainException, EntityNotFoundError
from app.modules.auth.models import User, UserRole
from app.modules.accounting.models import Account
from app.modules.accounting.ledger_service import LedgerService
from app.modules.founders.models import (
    DirectExpense,
    Founder,
    FounderPersonalExpense,
    ExpenseClaimStatus,
    FounderSettlement,
    FounderSettlementStatus,
    FounderContribution,
    FounderWithdrawal,
    CustomerPaymentReceipt,
    SharedEvent,
    SharedEventEntry,
    SharedEventKind,
)
from app.modules.founders.posting_service import (
    EventConflictError,
    from_cents,
    post_shared_event,
    reverse_shared_event,
    today_colombo,
)
from app.modules.founders.split_engine import simplify, to_cents
from app.modules.founders.schemas import (
    FounderSummary,
    FounderPersonalSummary,
    PairBalanceItem,
    PersonalActivityItem,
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
    VoidReasonRequest,
)

router = APIRouter(prefix="/founders", tags=["Four-Founder Financial Management"])


async def compute_shared_events_overview(db: AsyncSession) -> FounderFinancialOverview:
    """
    Phase 4 shared-events overview. Single source of truth: shared_events + shared_event_entries.
    Never reads founder_contributions, founder_withdrawals, capital_account, or drawings_account.
    net_balance = expenses_paid - expense_share - income_collected + income_share + transfers_sent - transfers_received
    """
    founders = list(
        (await db.execute(select(Founder).order_by(Founder.created_at, Founder.id))).scalars().all()
    )
    founder_by_id = {f.id: f for f in founders}

    # Initialize exact-cent accumulators per founder
    expenses_paid = {f.id: 0 for f in founders}
    expense_share = {f.id: 0 for f in founders}
    income_collected = {f.id: 0 for f in founders}
    income_share = {f.id: 0 for f in founders}
    transfers_sent = {f.id: 0 for f in founders}
    transfers_received = {f.id: 0 for f in founders}
    net_cents_map = {f.id: 0 for f in founders}

    # Actor/counterparty signed amounts from shared_events (reversals subtract)
    all_events = list((await db.execute(select(SharedEvent))).scalars().all())
    for ev in all_events:
        sign = -1 if ev.reversal_of_id is not None else 1
        amt = sign * to_cents(Decimal(str(ev.amount)))
        if ev.kind == SharedEventKind.EXPENSE.value:
            expenses_paid[ev.actor_founder_id] = expenses_paid.get(ev.actor_founder_id, 0) + amt
        elif ev.kind == SharedEventKind.INCOME.value:
            income_collected[ev.actor_founder_id] = income_collected.get(ev.actor_founder_id, 0) + amt
        elif ev.kind == SharedEventKind.TRANSFER.value:
            transfers_sent[ev.actor_founder_id] = transfers_sent.get(ev.actor_founder_id, 0) + amt
            if ev.counterparty_founder_id:
                transfers_received[ev.counterparty_founder_id] = (
                    transfers_received.get(ev.counterparty_founder_id, 0) + amt
                )

    # Participant shares & signed net_amount from shared_event_entries
    from app.modules.founders.models import SharedEventEntry

    entry_rows = (
        await db.execute(
            select(
                SharedEventEntry.founder_id,
                SharedEvent.kind,
                SharedEventEntry.share_amount,
                SharedEventEntry.net_amount,
            ).join(SharedEvent, SharedEventEntry.event_id == SharedEvent.id)
        )
    ).all()
    for fid, kind, share_amt, net_amt in entry_rows:
        share_c = to_cents(Decimal(str(share_amt)))
        net_c = to_cents(Decimal(str(net_amt)))
        net_cents_map[fid] = net_cents_map.get(fid, 0) + net_c
        if kind == SharedEventKind.EXPENSE.value:
            expense_share[fid] = expense_share.get(fid, 0) + share_c
        elif kind == SharedEventKind.INCOME.value:
            income_share[fid] = income_share.get(fid, 0) + share_c

    # Legacy SUBMITTED claims (if any pre-change rows exist) shown separately; new expenses post immediately (D1)
    pending_rows = (
        await db.execute(
            select(
                FounderPersonalExpense.founder_id,
                func.coalesce(func.sum(FounderPersonalExpense.amount), Decimal("0.00")),
            )
            .where(FounderPersonalExpense.status == ExpenseClaimStatus.SUBMITTED.value)
            .group_by(FounderPersonalExpense.founder_id)
        )
    ).all()
    pending_map = {fid: Decimal(str(total)).quantize(Decimal("0.01")) for fid, total in pending_rows}

    # Greedy pairwise simplification using pure integer-cent engine
    ordered_balances = {f.id: net_cents_map.get(f.id, 0) for f in founders}
    raw_transfers = simplify(ordered_balances)
    transfers = [
        SettlementTransfer(
            from_founder_id=src,
            from_founder_name=founder_by_id[src].display_name if src in founder_by_id else src,
            to_founder_id=dst,
            to_founder_name=founder_by_id[dst].display_name if dst in founder_by_id else dst,
            amount_lkr=from_cents(amt_c),
            description=(
                f"{founder_by_id[src].display_name if src in founder_by_id else src} pays "
                f"{founder_by_id[dst].display_name if dst in founder_by_id else dst} "
                f"LKR {from_cents(amt_c):,.2f}"
            ),
        )
        for src, dst, amt_c in raw_transfers
    ]

    total_expenses_dec = from_cents(sum(expenses_paid.values()))
    fair_share_dec = (
        from_cents(sum(expenses_paid.values()) // len(founders)) if founders else Decimal("0.00")
    )

    computed_positions: list[FounderSettlementPosition] = []
    for f in founders:
        bal_c = ordered_balances[f.id]
        bal_dec = from_cents(bal_c)
        if bal_c > 0:
            status_str = "TO_RECEIVE"
            status_lbl = f"To receive LKR {bal_dec:,.2f}"
            to_recv, to_pay = bal_dec, Decimal("0.00")
        elif bal_c < 0:
            status_str = "TO_PAY"
            abs_dec = from_cents(-bal_c)
            status_lbl = f"To pay LKR {abs_dec:,.2f}"
            to_recv, to_pay = Decimal("0.00"), abs_dec
        else:
            status_str = "SETTLED"
            status_lbl = "Settled (0.00 LKR)"
            to_recv, to_pay = Decimal("0.00"), Decimal("0.00")

        owed_to = sum((t.amount_lkr for t in transfers if t.from_founder_id == f.id), Decimal("0.00"))
        owed_by = sum((t.amount_lkr for t in transfers if t.to_founder_id == f.id), Decimal("0.00"))

        exp_paid_dec = from_cents(expenses_paid.get(f.id, 0))
        exp_share_dec = from_cents(expense_share.get(f.id, 0))
        inc_coll_dec = from_cents(income_collected.get(f.id, 0))
        inc_share_dec = from_cents(income_share.get(f.id, 0))
        tx_sent_dec = from_cents(transfers_sent.get(f.id, 0))
        tx_recv_dec = from_cents(transfers_received.get(f.id, 0))

        computed_positions.append(
            FounderSettlementPosition(
                founder_id=f.id,
                user_id=f.user_id,
                display_name=f.display_name,
                ownership_percentage=f.ownership_percentage,
                total_contributed_lkr=Decimal("0.00"),
                personal_expenses_paid_lkr=exp_paid_dec,
                customer_payments_received_lkr=inc_coll_dec,
                withdrawals_lkr=Decimal("0.00"),
                reimbursements_received_lkr=Decimal("0.00"),
                settlements_paid_lkr=tx_sent_dec,
                settlements_received_lkr=tx_recv_dec,
                amounts_owed_to_others_lkr=owed_to,
                amounts_owed_by_others_lkr=owed_by,
                total_net_invested_lkr=exp_paid_dec - inc_coll_dec + tx_sent_dec - tx_recv_dec,
                fair_share_lkr=exp_share_dec - inc_share_dec,
                net_balance_lkr=bal_dec,
                current_net_position_lkr=bal_dec,
                status=status_str,
                status_label=status_lbl,
                amount_to_receive_lkr=to_recv,
                amount_to_pay_lkr=to_pay,
                expenses_paid_lkr=exp_paid_dec,
                expense_share_lkr=exp_share_dec,
                income_collected_lkr=inc_coll_dec,
                income_share_lkr=inc_share_dec,
                transfers_sent_lkr=tx_sent_dec,
                transfers_received_lkr=tx_recv_dec,
                pending_claims_total_lkr=pending_map.get(f.id, Decimal("0.00")),
            )
        )

    settle_rows = (
        await db.execute(
            select(FounderSettlement)
            .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
            .order_by(desc(FounderSettlement.created_at))
        )
    ).scalars().all()
    uid_set = set()
    for s in settle_rows:
        if s.recorded_by_id:
            uid_set.add(s.recorded_by_id)
        if s.confirmed_by_id:
            uid_set.add(s.confirmed_by_id)
        if s.rejected_by_id:
            uid_set.add(s.rejected_by_id)
    user_names = await _user_names_map(db, uid_set)
    history = [_to_settlement_record(s, user_names) for s in settle_rows]

    return FounderFinancialOverview(
        total_pool_invested_lkr=total_expenses_dec,
        fair_share_per_founder_lkr=fair_share_dec,
        positions=computed_positions,
        simplified_settlement_transfers=transfers,
        settlements_history=history,
        total_group_expenditure_lkr=total_expenses_dec,
        per_founder_fair_share_lkr=fair_share_dec,
        transfers=transfers,
        use_shared_events=True,
    )


async def compute_founder_financial_overview(db: AsyncSession) -> FounderFinancialOverview:
    """
    Dispatches to the new shared-events overview when USE_SHARED_EVENTS_LEDGER is enabled;
    otherwise falls back to the legacy overview for instant rollback.
    """
    if settings.USE_SHARED_EVENTS_LEDGER:
        return await compute_shared_events_overview(db)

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
    uid_set = set()
    for s in settle_rows:
        if s.recorded_by_id:
            uid_set.add(s.recorded_by_id)
        if s.confirmed_by_id:
            uid_set.add(s.confirmed_by_id)
        if s.rejected_by_id:
            uid_set.add(s.rejected_by_id)
    user_names = await _user_names_map(db, uid_set)

    history = [_to_settlement_record(s, user_names) for s in settle_rows]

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


def compute_pairwise_balances_cents(
    founder_ids: list[str],
    events: list[SharedEvent],
    entries_by_event: dict[str, list[SharedEventEntry]],
) -> dict[str, dict[str, int]]:
    """
    Calculate exact integer-cent pair-by-pair balances from shared_events:
      - EXPENSE: each participant owes the payer their share (payer += share, participant -= share).
      - INCOME: the collector owes each participant their share (participant += share, collector -= share).
      - TRANSFER: adjusts balance between sender and recipient (sender += amount, recipient -= amount).
      - Reversals: EXPENSE/INCOME entries already carry negated share_amount; TRANSFER negates amount.

    Invariant: for every founder u, sum(pairs[u].values()) == net_balance[u].
    """
    pairs: dict[str, dict[str, int]] = {
        fid: {other: 0 for other in founder_ids if other != fid}
        for fid in founder_ids
    }

    for ev in events:
        if ev.kind == SharedEventKind.EXPENSE.value:
            payer = ev.actor_founder_id
            for entry in entries_by_event.get(ev.id, []):
                other = entry.founder_id
                if other == payer:
                    continue
                share_c = to_cents(Decimal(str(entry.share_amount)))
                if share_c == 0:
                    continue
                pairs.setdefault(payer, {})[other] = pairs.get(payer, {}).get(other, 0) + share_c
                pairs.setdefault(other, {})[payer] = pairs.get(other, {}).get(payer, 0) - share_c
        elif ev.kind == SharedEventKind.INCOME.value:
            collector = ev.actor_founder_id
            for entry in entries_by_event.get(ev.id, []):
                other = entry.founder_id
                if other == collector:
                    continue
                share_c = to_cents(Decimal(str(entry.share_amount)))
                if share_c == 0:
                    continue
                pairs.setdefault(other, {})[collector] = pairs.get(other, {}).get(collector, 0) + share_c
                pairs.setdefault(collector, {})[other] = pairs.get(collector, {}).get(other, 0) - share_c
        elif ev.kind == SharedEventKind.TRANSFER.value:
            sender = ev.actor_founder_id
            recipient = ev.counterparty_founder_id
            if not recipient or recipient == sender:
                continue
            sign = -1 if ev.reversal_of_id is not None else 1
            amt_c = sign * to_cents(Decimal(str(ev.amount)))
            if amt_c == 0:
                continue
            pairs.setdefault(sender, {})[recipient] = pairs.get(sender, {}).get(recipient, 0) + amt_c
            pairs.setdefault(recipient, {})[sender] = pairs.get(recipient, {}).get(sender, 0) - amt_c

    return pairs


def _format_rs(amount_dec: Decimal) -> str:
    return f"Rs. {amount_dec:,.2f}"


@router.get("/my-summary", response_model=FounderPersonalSummary)
async def get_my_personal_summary(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT))],
):
    """
    Personal summary for the logged-in founder, computed pair-by-pair from shared_events:
      - Overall headline ("You are owed Rs. X overall", "You owe Rs. X overall", "You are settled up")
      - Non-zero pair balances with each other founder (sum equals net_balance_lkr exactly)
      - Chronological activity list labelled "you lent", "you borrowed", or "not involved"
    """
    founders = list(
        (await db.execute(select(Founder).order_by(Founder.created_at, Founder.id))).scalars().all()
    )
    me = next((f for f in founders if f.user_id == current_user.id), None)
    if not me:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Founder profile not linked to current user account.",
        )

    founder_by_id = {f.id: f for f in founders}
    founder_ids = [f.id for f in founders]

    events = list(
        (
            await db.execute(
                select(SharedEvent).order_by(desc(SharedEvent.occurred_on), desc(SharedEvent.seq))
            )
        )
        .scalars()
        .all()
    )
    all_entries = list((await db.execute(select(SharedEventEntry))).scalars().all())
    entries_by_event: dict[str, list[SharedEventEntry]] = {}
    for e in all_entries:
        entries_by_event.setdefault(e.event_id, []).append(e)

    # Exact pair-by-pair balances
    pairs = compute_pairwise_balances_cents(founder_ids, events, entries_by_event)
    my_pairs = pairs.get(me.id, {})
    pair_sum_c = sum(my_pairs.values())

    # Net balances across all founders from shared_event_entries
    net_balances_cents: dict[str, int] = {f.id: 0 for f in founders}
    for e in all_entries:
        if e.founder_id in net_balances_cents:
            net_balances_cents[e.founder_id] += to_cents(Decimal(str(e.net_amount)))
    my_net_c = net_balances_cents.get(me.id, 0)
    net_dec = from_cents(my_net_c)
    pair_sum_dec = from_cents(pair_sum_c)

    # Simplified group settlement plan (greedy largest-debtor -> largest-creditor)
    suggested_transfers: list[PairBalanceItem] = []
    other_group_transfers: list[SettlementTransfer] = []
    if sum(net_balances_cents.values()) == 0:
        for from_id, to_id, amt_c in simplify(net_balances_cents):
            if amt_c <= 0:
                continue
            from_name = founder_by_id[from_id].display_name if from_id in founder_by_id else from_id
            to_name = founder_by_id[to_id].display_name if to_id in founder_by_id else to_id
            amt_dec = from_cents(amt_c)
            if to_id == me.id:
                suggested_transfers.append(
                    PairBalanceItem(
                        founder_id=from_id,
                        display_name=from_name,
                        amount_lkr=amt_dec,
                        abs_amount_lkr=amt_dec,
                        direction="OWED_TO_YOU",
                        label=f"{from_name} owes you {_format_rs(amt_dec)}",
                    )
                )
            elif from_id == me.id:
                suggested_transfers.append(
                    PairBalanceItem(
                        founder_id=to_id,
                        display_name=to_name,
                        amount_lkr=-amt_dec,
                        abs_amount_lkr=amt_dec,
                        direction="YOU_OWE",
                        label=f"You owe {to_name} {_format_rs(amt_dec)}",
                    )
                )
            else:
                other_group_transfers.append(
                    SettlementTransfer(
                        from_founder_id=from_id,
                        from_founder_name=from_name,
                        to_founder_id=to_id,
                        to_founder_name=to_name,
                        amount_lkr=amt_dec,
                        description=f"{from_name} pays {to_name} {_format_rs(amt_dec)}",
                    )
                )
    suggested_transfers.sort(key=lambda item: (-abs(item.amount_lkr), item.display_name.lower()))
    other_group_transfers.sort(
        key=lambda t: (-t.amount_lkr, t.from_founder_name.lower(), t.to_founder_name.lower())
    )

    if my_net_c > 0:
        status_str = "TO_RECEIVE"
        headline = f"You are owed {_format_rs(net_dec)} overall"
    elif my_net_c < 0:
        status_str = "TO_PAY"
        headline = f"You owe {_format_rs(from_cents(-my_net_c))} overall"
    else:
        status_str = "SETTLED"
        headline = "You are settled up"

    pair_items: list[PairBalanceItem] = []
    for other_id, amt_c in my_pairs.items():
        if amt_c == 0:
            continue
        other_name = founder_by_id[other_id].display_name if other_id in founder_by_id else other_id
        abs_dec = from_cents(abs(amt_c))
        if amt_c > 0:
            direction = "OWED_TO_YOU"
            label = f"{other_name} owes you {_format_rs(abs_dec)}"
        else:
            direction = "YOU_OWE"
            label = f"You owe {other_name} {_format_rs(abs_dec)}"
        pair_items.append(
            PairBalanceItem(
                founder_id=other_id,
                display_name=other_name,
                amount_lkr=from_cents(amt_c),
                abs_amount_lkr=abs_dec,
                direction=direction,
                label=label,
            )
        )
    pair_items.sort(key=lambda item: (-abs(item.amount_lkr), item.display_name.lower()))

    # Batch-load source titles/descriptions for activity feed
    claim_ids = {ev.source_id for ev in events if ev.source_type == "EXPENSE_CLAIM"}
    direct_ids = {ev.source_id for ev in events if ev.source_type == "DIRECT_EXPENSE"}
    rcpt_ids = {ev.source_id for ev in events if ev.source_type == "PAYMENT_RECEIPT"}
    settle_ids = {ev.source_id for ev in events if ev.source_type == "SETTLEMENT"}

    claim_map: dict[str, tuple[str, str]] = {}
    if claim_ids:
        for cid, vendor, desc_text in (
            await db.execute(
                select(FounderPersonalExpense.id, FounderPersonalExpense.vendor, FounderPersonalExpense.description)
                .where(FounderPersonalExpense.id.in_(claim_ids))
            )
        ).all():
            claim_map[cid] = (vendor, desc_text)

    direct_map: dict[str, tuple[str, str]] = {}
    if direct_ids:
        for did, vendor, desc_text in (
            await db.execute(
                select(DirectExpense.id, DirectExpense.vendor, DirectExpense.description)
                .where(DirectExpense.id.in_(direct_ids))
            )
        ).all():
            direct_map[did] = (vendor, desc_text)

    rcpt_map: dict[str, tuple[str, str, Optional[str], Optional[str], Optional[str]]] = {}
    if rcpt_ids:
        from app.modules.commercial.models import Order

        for rid, rnum, pm, notes, order_cust, order_num in (
            await db.execute(
                select(
                    CustomerPaymentReceipt.id,
                    CustomerPaymentReceipt.receipt_number,
                    CustomerPaymentReceipt.payment_method,
                    CustomerPaymentReceipt.notes,
                    Order.customer_name,
                    Order.order_number,
                )
                .outerjoin(Order, CustomerPaymentReceipt.order_id == Order.id)
                .where(CustomerPaymentReceipt.id.in_(rcpt_ids))
            )
        ).all():
            cust_name = order_cust
            if not cust_name and notes and " — " in notes:
                cust_name = notes.split(" — ", 1)[0].strip()
            rcpt_map[rid] = (rnum, pm, cust_name, order_num, notes)

    settle_map: dict[str, str] = {}
    if settle_ids:
        for sid, desc_text in (
            await db.execute(
                select(FounderSettlement.id, FounderSettlement.description)
                .where(FounderSettlement.id.in_(settle_ids))
            )
        ).all():
            settle_map[sid] = desc_text

    activity: list[PersonalActivityItem] = []
    for ev in events:
        is_rev = ev.reversal_of_id is not None
        actor_name = founder_by_id[ev.actor_founder_id].display_name if ev.actor_founder_id in founder_by_id else "Unknown"
        actor_label = "You" if ev.actor_founder_id == me.id else actor_name
        cp_id = ev.counterparty_founder_id
        cp_name = founder_by_id[cp_id].display_name if cp_id and cp_id in founder_by_id else None
        cp_label = "you" if cp_id == me.id else cp_name

        total_dec = Decimal(str(ev.amount)).quantize(Decimal("0.01"))
        ev_entries = entries_by_event.get(ev.id, [])
        my_entry = next((e for e in ev_entries if e.founder_id == me.id), None)
        my_entry_net_c = to_cents(Decimal(str(my_entry.net_amount))) if my_entry else 0

        if my_entry_net_c > 0:
            involvement = "lent"
            label = "you lent"
            my_amt_dec = from_cents(my_entry_net_c)
        elif my_entry_net_c < 0:
            involvement = "borrowed"
            label = "you borrowed"
            my_amt_dec = from_cents(-my_entry_net_c)
        else:
            involvement = "not_involved"
            label = "not involved"
            my_amt_dec = Decimal("0.00")

        if ev.kind == SharedEventKind.EXPENSE.value:
            src = claim_map.get(ev.source_id) or direct_map.get(ev.source_id)
            title = f"{src[0]} — {src[1]}" if src else "Business Expense"
            if is_rev:
                title = f"Voided: {title}"
                summary = f"Reversed expense originally paid by {actor_label} ({_format_rs(total_dec)})"
            else:
                summary = f"{actor_label} paid {_format_rs(total_dec)}"
        elif ev.kind == SharedEventKind.INCOME.value:
            rinfo = rcpt_map.get(ev.source_id)
            if rinfo:
                rnum, pm, cust_name, order_num, notes = rinfo
                if cust_name:
                    title = f"{actor_name} received {_format_rs(total_dec)} from {cust_name}"
                else:
                    title = f"{actor_name} received {_format_rs(total_dec)}"
                if is_rev:
                    title = f"Voided: {title}"
                    summary = f"Reversed payment · {rnum} ({pm})"
                elif order_num:
                    summary = f"Order {order_num} · {pm}"
                elif notes:
                    summary = f"{notes} · {pm}"
                else:
                    summary = f"Customer payment · {pm}"
            else:
                title = f"{actor_name} received {_format_rs(total_dec)}"
                if is_rev:
                    title = f"Voided: {title}"
                    summary = f"Reversed income collected by {actor_label} ({_format_rs(total_dec)})"
                else:
                    summary = f"Customer payment"
        else:  # TRANSFER (labels only; balance calculation unchanged)
            sdesc = (settle_map.get(ev.source_id) or "").strip()
            if sdesc:
                title = f"Voided Settlement · {sdesc}" if is_rev else f"Settlement · {sdesc}"
            else:
                title = "Voided Settlement" if is_rev else "Settlement"

            if me.id == ev.actor_founder_id:
                involvement = "paid"
                label = "you paid"
                my_amt_dec = total_dec
                summary = (
                    f"Reversed: You paid {cp_name or 'co-founder'}"
                    if is_rev
                    else f"You paid {cp_name or 'co-founder'}"
                )
            elif me.id == cp_id:
                involvement = "received"
                label = "you received"
                my_amt_dec = total_dec
                summary = (
                    f"Reversed: {actor_name} paid you"
                    if is_rev
                    else f"{actor_name} paid you"
                )
            else:
                involvement = "not_involved"
                label = "not involved"
                my_amt_dec = Decimal("0.00")
                summary = (
                    f"Reversed: {actor_name} paid {cp_name or 'co-founder'}"
                    if is_rev
                    else f"{actor_name} paid {cp_name or 'co-founder'}"
                )

        activity.append(
            PersonalActivityItem(
                event_id=ev.id,
                seq=ev.seq,
                kind=ev.kind,
                occurred_on=ev.occurred_on,
                is_reversal=is_rev,
                title=title,
                description=summary,
                total_amount_lkr=total_dec,
                actor_founder_id=ev.actor_founder_id,
                actor_founder_name=actor_name,
                counterparty_founder_id=cp_id,
                counterparty_founder_name=cp_name,
                involvement=involvement,
                label=label,
                my_amount_lkr=my_amt_dec,
                my_net_lkr=from_cents(my_entry_net_c),
                source_type=ev.source_type,
                source_id=ev.source_id,
            )
        )

    return FounderPersonalSummary(
        founder_id=me.id,
        user_id=me.user_id,
        display_name=me.display_name,
        net_balance_lkr=net_dec,
        headline=headline,
        status=status_str,
        pair_balances=pair_items,
        pair_sum_lkr=pair_sum_dec,
        suggested_transfers=suggested_transfers,
        other_group_transfers=other_group_transfers,
        activity=activity,
    )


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
    uid_set = set()
    for s in settle_rows:
        if s.recorded_by_id:
            uid_set.add(s.recorded_by_id)
        if s.confirmed_by_id:
            uid_set.add(s.confirmed_by_id)
        if s.rejected_by_id:
            uid_set.add(s.rejected_by_id)
    user_names = await _user_names_map(db, uid_set)

    return [_to_settlement_record(s, user_names) for s in settle_rows]


async def _user_names_map(db: AsyncSession, user_ids: set[str]) -> dict[str, str]:
    clean_ids = {uid for uid in user_ids if uid}
    if not clean_ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(clean_ids)))).all()
    return {uid: name for uid, name in rows}


def _to_settlement_record(s: FounderSettlement, user_names: dict[str, str]) -> FounderSettlementRecord:
    return FounderSettlementRecord(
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
        recorded_by_name=user_names.get(s.recorded_by_id) if s.recorded_by_id else None,
        confirmed_by_name=user_names.get(s.confirmed_by_id) if s.confirmed_by_id else None,
        confirmed_at=s.confirmed_at,
        rejected_by_name=user_names.get(s.rejected_by_id) if s.rejected_by_id else None,
        rejected_at=s.rejected_at,
        reject_reason=s.reject_reason,
        created_at=s.created_at,
    )


def _to_claim_response(
    c: FounderPersonalExpense,
    founder_name: str,
    category_name: Optional[str],
    *,
    added_by_id: Optional[str] = None,
    added_by_name: Optional[str] = None,
    voided_by_name: Optional[str] = None,
) -> PersonalExpenseClaimResponse:
    return PersonalExpenseClaimResponse(
        id=c.id,
        expense_number=c.expense_number,
        founder_id=c.founder_id,
        founder_name=founder_name,
        vendor=c.vendor,
        category_account_id=c.category_account_id,
        category_account_name=category_name,
        amount=c.amount,
        description=c.description,
        receipt_file_path=c.receipt_file_path,
        status=c.status,
        purchase_date=c.purchase_date,
        split_method=c.split_method or "EQUAL",
        split_inputs=c.split_inputs,
        approved_by_id=c.approved_by_id,
        added_by_id=added_by_id,
        added_by_name=added_by_name or founder_name,
        voided_at=c.voided_at,
        voided_by_id=c.voided_by,
        voided_by_name=voided_by_name,
        void_reason=c.void_reason,
        created_at=c.created_at,
    )


@router.post("/settlements", response_model=FounderSettlementRecord, status_code=status.HTTP_201_CREATED)
async def record_founder_settlement(
    payload: CreateSettlementRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Record an inter-founder settlement and post the TRANSFER SharedEvent + JE immediately
    in one atomic transaction (no receiver confirmation step). Can be voided later with a reason.
    """
    from_founder_id = payload.from_founder_id
    if not from_founder_id:
        founder = (
            await db.execute(select(Founder).where(Founder.user_id == current_user.id))
        ).scalar_one_or_none()
        if not founder:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="from_founder_id is required when the caller is not linked to a founder profile.",
            )
        from_founder_id = founder.id

    if from_founder_id == payload.to_founder_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot record settlement between the same founder.",
        )

    from_founder = (await db.execute(select(Founder).where(Founder.id == from_founder_id))).scalar_one_or_none()
    if not from_founder:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid from_founder_id.")
    to_founder = (await db.execute(select(Founder).where(Founder.id == payload.to_founder_id))).scalar_one_or_none()
    if not to_founder:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid to_founder_id.")

    now = datetime.now(timezone.utc)
    settlement_date = payload.settlement_date or today_colombo()
    settlement_number = f"FSET-{settlement_date.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    settlement = FounderSettlement(
        settlement_number=settlement_number,
        from_founder_id=from_founder.id,
        to_founder_id=to_founder.id,
        amount=payload.amount_lkr,
        settlement_date=settlement_date,
        description=payload.description,
        status=FounderSettlementStatus.CONFIRMED.value,
        recorded_by_id=current_user.id,
        confirmed_by_id=current_user.id,
        confirmed_at=now,
    )
    db.add(settlement)
    await db.flush()

    await post_shared_event(
        db,
        kind=SharedEventKind.TRANSFER.value,
        amount=settlement.amount,
        actor_founder_id=settlement.from_founder_id,
        counterparty_founder_id=settlement.to_founder_id,
        source_type="SETTLEMENT",
        source_id=settlement.id,
        description=settlement.description,
        occurred_on=settlement.settlement_date,
        created_by=current_user.id,
        source_document=settlement.settlement_number,
    )

    await db.commit()
    await db.refresh(settlement)

    loaded = (
        await db.execute(
            select(FounderSettlement)
            .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
            .where(FounderSettlement.id == settlement.id)
        )
    ).scalar_one()
    names = await _user_names_map(db, {loaded.recorded_by_id, loaded.confirmed_by_id, loaded.rejected_by_id})
    return _to_settlement_record(loaded, names)


@router.post("/settlements/{settlement_id}/void", response_model=FounderSettlementRecord)
async def void_founder_settlement(
    settlement_id: str,
    payload: VoidReasonRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Void a posted settlement by posting a reversal TRANSFER SharedEvent + JE (reason required)."""
    stmt = (
        select(FounderSettlement)
        .options(selectinload(FounderSettlement.from_founder), selectinload(FounderSettlement.to_founder))
        .where(FounderSettlement.id == settlement_id)
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    settlement = (await db.execute(stmt)).scalar_one_or_none()
    if not settlement:
        raise HTTPException(status_code=404, detail="Settlement not found.")

    if settlement.status == "VOIDED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Settlement is already voided.")

    if settlement.status != FounderSettlementStatus.CONFIRMED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only CONFIRMED settlements can be voided (current: '{settlement.status}').",
        )

    event = (
        await db.execute(
            select(SharedEvent).where(
                SharedEvent.source_type == "SETTLEMENT",
                SharedEvent.source_id == settlement.id,
                SharedEvent.reversal_of_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No posted shared event found for this settlement.",
        )

    await reverse_shared_event(
        db,
        original_event_id=event.id,
        reason=payload.reason,
        reversed_by=current_user.id,
    )

    settlement.status = "VOIDED"
    settlement.rejected_by_id = current_user.id
    settlement.rejected_at = datetime.now(timezone.utc)
    settlement.reject_reason = payload.reason
    await db.commit()
    await db.refresh(settlement)

    names = await _user_names_map(db, {settlement.recorded_by_id, settlement.confirmed_by_id, settlement.rejected_by_id})
    return _to_settlement_record(settlement, names)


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
    """List out-of-pocket founder expenses with who added and who voided each."""
    query = (
        select(FounderPersonalExpense)
        .options(selectinload(FounderPersonalExpense.founder))
        .order_by(desc(FounderPersonalExpense.created_at))
    )
    result = await db.execute(query)
    claims = result.scalars().all()
    if not claims:
        return []

    claim_ids = [c.id for c in claims]
    event_rows = (
        await db.execute(
            select(SharedEvent.source_id, SharedEvent.created_by).where(
                SharedEvent.source_type == "EXPENSE_CLAIM",
                SharedEvent.source_id.in_(claim_ids),
                SharedEvent.reversal_of_id.is_(None),
            )
        )
    ).all()
    event_creator_by_claim = {src_id: created_by for src_id, created_by in event_rows}

    user_ids: set[str] = set()
    for c in claims:
        added_uid = event_creator_by_claim.get(c.id) or (c.founder.user_id if c.founder else None)
        if added_uid:
            user_ids.add(added_uid)
        if c.voided_by:
            user_ids.add(c.voided_by)
    user_names = await _user_names_map(db, user_ids)

    category_ids = {c.category_account_id for c in claims if c.category_account_id}
    cat_map: dict[str, str] = {}
    if category_ids:
        cat_rows = (
            await db.execute(select(Account.id, Account.name).where(Account.id.in_(category_ids)))
        ).all()
        cat_map = {aid: name for aid, name in cat_rows}

    response = []
    for c in claims:
        added_uid = event_creator_by_claim.get(c.id) or (c.founder.user_id if c.founder else None)
        founder_name = c.founder.display_name if c.founder else "Unknown"
        response.append(
            _to_claim_response(
                c,
                founder_name,
                cat_map.get(c.category_account_id),
                added_by_id=added_uid,
                added_by_name=user_names.get(added_uid) if added_uid else founder_name,
                voided_by_name=user_names.get(c.voided_by) if c.voided_by else None,
            )
        )
    return response


@router.post("/expenses", response_model=PersonalExpenseClaimResponse, status_code=status.HTTP_201_CREATED)
async def submit_personal_expense_claim(
    payload: PersonalExpenseClaimCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """
    Record an out-of-pocket founder expense and post it immediately to shared events
    and the double-entry general ledger in a single transaction (no approval step).
    """
    founder = (
        await db.execute(select(Founder).where(Founder.user_id == current_user.id))
    ).scalar_one_or_none()
    if not founder:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Current user is not linked to a founder profile.",
        )

    category_acc = (
        await db.execute(select(Account).where(Account.id == payload.category_account_id))
    ).scalar_one_or_none()
    if not category_acc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid category_account_id.",
        )

    occurred_on = payload.purchase_date or today_colombo()
    expense_number = f"FEXP-{occurred_on.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"

    claim = FounderPersonalExpense(
        expense_number=expense_number,
        founder_id=founder.id,
        purchase_date=occurred_on,
        vendor=payload.vendor,
        category_account_id=payload.category_account_id,
        amount=payload.amount,
        description=payload.description,
        split_method=payload.split_method,
        split_inputs=payload.split_inputs,
        status=ExpenseClaimStatus.POSTED.value,
    )
    db.add(claim)
    await db.flush()

    event = await post_shared_event(
        db,
        kind=SharedEventKind.EXPENSE.value,
        amount=claim.amount,
        actor_founder_id=founder.id,
        ledger_account_id=claim.category_account_id,
        source_type="EXPENSE_CLAIM",
        source_id=claim.id,
        description=f"Partner Expense ({founder.display_name}): {claim.description}",
        occurred_on=claim.purchase_date,
        split_method=claim.split_method or "EQUAL",
        split_inputs=claim.split_inputs,
        created_by=current_user.id,
        source_document=claim.expense_number,
        journal_entry_number=f"JE-FEXP-{claim.expense_number}",
    )
    claim.journal_entry_id = event.journal_entry_id
    await db.commit()
    await db.refresh(claim)

    return _to_claim_response(
        claim,
        founder.display_name,
        category_acc.name,
        added_by_id=current_user.id,
        added_by_name=current_user.full_name,
    )


@router.post("/expenses/{claim_id}/void", response_model=PersonalExpenseClaimResponse)
async def void_personal_expense_claim(
    claim_id: str,
    payload: VoidReasonRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Void a posted expense by posting a reversal SharedEvent and JE (reason required)."""
    stmt = (
        select(FounderPersonalExpense)
        .options(selectinload(FounderPersonalExpense.founder))
        .where(FounderPersonalExpense.id == claim_id)
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    claim = (await db.execute(stmt)).scalar_one_or_none()
    if not claim:
        raise EntityNotFoundError("FounderPersonalExpense", claim_id)

    if claim.status == ExpenseClaimStatus.VOIDED.value or claim.voided_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Expense is already voided.")

    if claim.status not in (ExpenseClaimStatus.POSTED.value, ExpenseClaimStatus.APPROVED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only POSTED expenses can be voided (current: '{claim.status}').",
        )

    event = (
        await db.execute(
            select(SharedEvent).where(
                SharedEvent.source_type == "EXPENSE_CLAIM",
                SharedEvent.source_id == claim.id,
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
        reason=payload.reason,
        reversed_by=current_user.id,
    )

    claim.status = ExpenseClaimStatus.VOIDED.value
    claim.voided_at = datetime.now(timezone.utc)
    claim.voided_by = current_user.id
    claim.void_reason = payload.reason
    await db.commit()
    await db.refresh(claim)

    added_uid = event.created_by or (claim.founder.user_id if claim.founder else None)
    user_names = await _user_names_map(db, {added_uid, current_user.id})
    category_acc = (await db.execute(select(Account).where(Account.id == claim.category_account_id))).scalar_one_or_none()
    return _to_claim_response(
        claim,
        claim.founder.display_name,
        category_acc.name if category_acc else None,
        added_by_id=added_uid,
        added_by_name=user_names.get(added_uid) if added_uid else claim.founder.display_name,
        voided_by_name=user_names.get(current_user.id, current_user.full_name),
    )


@router.post("/expenses/{claim_id}/reimburse")
async def reimburse_personal_expense_claim(
    claim_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.FOUNDER, UserRole.SUPER_ADMIN))],
):
    """Retired endpoint (C1). Repayments are recorded as inter-founder settlements ('Settle up')."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Reimbursement endpoint is retired. Use inter-founder settlement transfers ('Settle up') instead.",
    )

