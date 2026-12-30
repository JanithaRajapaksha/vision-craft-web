"""Regression tests for simplified group transfers in GET /api/v1/founders/my-summary."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.modules.accounting.models import Account
from app.modules.auth.models import User
from app.modules.founders.models import DirectExpense, Founder, SharedEventKind
from app.modules.founders.posting_service import post_shared_event


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(data={"sub": user.id, "role": user.role, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_my_summary_returns_simplified_transfers_matching_group_plan(
    async_client: AsyncClient, db_session: AsyncSession
):
    founders = {
        f.display_name: f
        for f in (await db_session.execute(select(Founder))).scalars().all()
    }
    users = {
        u.id: u
        for u in (await db_session.execute(select(User))).scalars().all()
    }
    exp_acc = (
        await db_session.execute(select(Account).where(Account.classification == "EXPENSE"))
    ).scalars().first()
    rev_acc = (
        await db_session.execute(select(Account).where(Account.classification == "REVENUE"))
    ).scalars().first()
    assert exp_acc is not None and rev_acc is not None

    janitha = founders["Janitha"]
    thakshila = founders["Thakshila"]
    lalitha = founders["Lalitha"]
    melanka = founders["Melanka"]

    # Income: Janitha collected 1,395, Thakshila collected 22,850 (total 24,245)
    for collector, amt, label in (
        (janitha, Decimal("1395.00"), "Janitha income"),
        (thakshila, Decimal("22850.00"), "Thakshila income"),
    ):
        await post_shared_event(
            db_session,
            kind=SharedEventKind.INCOME.value,
            amount=amt,
            actor_founder_id=collector.id,
            ledger_account_id=rev_acc.id,
            source_type="PAYMENT_RECEIPT",
            source_id=str(uuid.uuid4()),
            description=label,
            occurred_on=date(2026, 12, 13),
            journal_entry_number=f"JE-INC-{uuid.uuid4().hex[:6].upper()}",
        )

    # Expenses: Thakshila paid 6,700
    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=f"DIR-{uuid.uuid4().hex[:6].upper()}",
        paid_by_founder_id=thakshila.id,
        expense_account_id=exp_acc.id,
        amount=Decimal("6700.00"),
        vendor="Workshop",
        description="Filament + paint + domain",
        occurred_on=date(2026, 12, 13),
    )
    db_session.add(direct)
    await db_session.flush()
    await post_shared_event(
        db_session,
        kind=SharedEventKind.EXPENSE.value,
        amount=Decimal("6700.00"),
        actor_founder_id=thakshila.id,
        ledger_account_id=exp_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description="Expenses",
        occurred_on=date(2026, 12, 13),
        split_method="EQUAL",
        journal_entry_number=f"JE-EXP-{uuid.uuid4().hex[:6].upper()}",
    )
    await db_session.commit()

    # Check Janitha's view
    j_res = await async_client.get(
        "/api/v1/founders/my-summary",
        headers=_auth_header(users[janitha.user_id]),
    )
    assert j_res.status_code == 200, j_res.text
    j_data = j_res.json()
    assert Decimal(str(j_data["net_balance_lkr"])) == Decimal("2991.25")
    # Simplified: Janitha only receives Rs. 2,991.25 from Thakshila
    assert len(j_data["suggested_transfers"]) == 1
    assert j_data["suggested_transfers"][0]["display_name"] == "Thakshila"
    assert j_data["suggested_transfers"][0]["direction"] == "OWED_TO_YOU"
    assert Decimal(str(j_data["suggested_transfers"][0]["abs_amount_lkr"])) == Decimal("2991.25")
    # Other group transfers shown for transparency (2B)
    assert len(j_data["other_group_transfers"]) == 2
    other_pairs = {
        (t["from_founder_name"], t["to_founder_name"], Decimal(str(t["amount_lkr"])))
        for t in j_data["other_group_transfers"]
    }
    assert other_pairs == {
        ("Thakshila", "Lalitha", Decimal("4386.25")),
        ("Thakshila", "Melanka", Decimal("4386.25")),
    }
    # Raw pair_balances preserved for optional full breakdown (1B)
    assert len(j_data["pair_balances"]) == 3
    assert Decimal(str(j_data["pair_sum_lkr"])) == Decimal("2991.25")

    # Check Thakshila's view
    t_res = await async_client.get(
        "/api/v1/founders/my-summary",
        headers=_auth_header(users[thakshila.user_id]),
    )
    assert t_res.status_code == 200
    t_data = t_res.json()
    assert Decimal(str(t_data["net_balance_lkr"])) == Decimal("-11763.75")
    assert len(t_data["suggested_transfers"]) == 3
    assert t_data["other_group_transfers"] == []
    assert all(x["direction"] == "YOU_OWE" for x in t_data["suggested_transfers"])

    # Now record the 3 simplified transfers from Thakshila
    for recipient, amt in (
        (janitha, Decimal("2991.25")),
        (lalitha, Decimal("4386.25")),
        (melanka, Decimal("4386.25")),
    ):
        await post_shared_event(
            db_session,
            kind=SharedEventKind.TRANSFER.value,
            amount=amt,
            actor_founder_id=thakshila.id,
            counterparty_founder_id=recipient.id,
            source_type="SETTLEMENT",
            source_id=str(uuid.uuid4()),
            description=f"Thakshila settles {recipient.display_name}",
            occurred_on=date(2026, 12, 30),
            journal_entry_number=f"JE-SET-{uuid.uuid4().hex[:6].upper()}",
        )
    await db_session.commit()

    # After those 3 transfers, every founder has 0.00 net balance and NO suggested transfers
    for f in (janitha, lalitha, melanka, thakshila):
        res = await async_client.get(
            "/api/v1/founders/my-summary",
            headers=_auth_header(users[f.user_id]),
        )
        assert res.status_code == 200
        body = res.json()
        assert Decimal(str(body["net_balance_lkr"])) == Decimal("0.00")
        assert body["suggested_transfers"] == []
        assert body["other_group_transfers"] == []


@pytest.mark.asyncio
async def test_simplify_uses_net_balance_not_raw_income_collected(
    async_client: AsyncClient, db_session: AsyncSession
):
    founders = {
        f.display_name: f
        for f in (await db_session.execute(select(Founder))).scalars().all()
    }
    users = {
        u.id: u
        for u in (await db_session.execute(select(User))).scalars().all()
    }
    exp_acc = (
        await db_session.execute(select(Account).where(Account.classification == "EXPENSE"))
    ).scalars().first()
    rev_acc = (
        await db_session.execute(select(Account).where(Account.classification == "REVENUE"))
    ).scalars().first()
    assert exp_acc is not None and rev_acc is not None

    thakshila = founders["Thakshila"]
    # Thakshila collects 4,000 income AND pays 12,000 expense -> net owed +8,000 (NOT debtor!)
    await post_shared_event(
        db_session,
        kind=SharedEventKind.INCOME.value,
        amount=Decimal("4000.00"),
        actor_founder_id=thakshila.id,
        ledger_account_id=rev_acc.id,
        source_type="PAYMENT_RECEIPT",
        source_id=str(uuid.uuid4()),
        description="Income",
        occurred_on=date(2026, 12, 20),
        journal_entry_number=f"JE-INC-{uuid.uuid4().hex[:6].upper()}",
    )
    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=f"DIR-{uuid.uuid4().hex[:6].upper()}",
        paid_by_founder_id=thakshila.id,
        expense_account_id=exp_acc.id,
        amount=Decimal("12000.00"),
        vendor="Big Supplier",
        description="Big expense",
        occurred_on=date(2026, 12, 20),
    )
    db_session.add(direct)
    await db_session.flush()
    await post_shared_event(
        db_session,
        kind=SharedEventKind.EXPENSE.value,
        amount=Decimal("12000.00"),
        actor_founder_id=thakshila.id,
        ledger_account_id=exp_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description="Big expense",
        occurred_on=date(2026, 12, 20),
        split_method="EQUAL",
        journal_entry_number=f"JE-EXP-{uuid.uuid4().hex[:6].upper()}",
    )
    await db_session.commit()

    res = await async_client.get(
        "/api/v1/founders/my-summary",
        headers=_auth_header(users[thakshila.user_id]),
    )
    assert res.status_code == 200
    body = res.json()
    assert Decimal(str(body["net_balance_lkr"])) == Decimal("6000.00")
    assert all(t["direction"] == "OWED_TO_YOU" for t in body["suggested_transfers"])
    assert len(body["suggested_transfers"]) == 3
