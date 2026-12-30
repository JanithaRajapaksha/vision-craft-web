"""Regression tests for _get_active_founders_for_date and backdated shared events."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounting.models import Account
from app.modules.founders.models import DirectExpense, Founder, SharedEventEntry, SharedEventKind
from app.modules.founders.posting_service import post_shared_event


@pytest.mark.asyncio
async def test_backdated_event_before_all_founders_active_from_succeeds(db_session: AsyncSession):
    founders = (await db_session.execute(select(Founder))).scalars().all()
    assert len(founders) >= 2
    for f in founders:
        f.active_from = date(2026, 12, 24)
    await db_session.commit()

    exp_acc = (
        await db_session.execute(select(Account).where(Account.classification == "EXPENSE"))
    ).scalars().first()
    assert exp_acc is not None

    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=f"DIR-{uuid.uuid4().hex[:6].upper()}",
        paid_by_founder_id=founders[0].id,
        expense_account_id=exp_acc.id,
        amount=Decimal("400.00"),
        vendor="Backdated Vendor",
        description="December 13 purchase",
        occurred_on=date(2026, 12, 13),
    )
    db_session.add(direct)
    await db_session.flush()

    event = await post_shared_event(
        db_session,
        kind=SharedEventKind.EXPENSE.value,
        amount=Decimal("400.00"),
        actor_founder_id=founders[0].id,
        ledger_account_id=exp_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description="Backdated expense",
        occurred_on=date(2026, 12, 13),
        split_method="EQUAL",
        journal_entry_number=f"JE-BACK-{uuid.uuid4().hex[:6].upper()}",
    )
    await db_session.commit()

    entries = (
        await db_session.execute(
            select(SharedEventEntry).where(SharedEventEntry.event_id == event.id)
        )
    ).scalars().all()
    assert event.occurred_on == date(2026, 12, 13)
    assert len(entries) == len(founders)


@pytest.mark.asyncio
async def test_late_joiner_still_excluded_when_other_founders_are_active(db_session: AsyncSession):
    founders = (await db_session.execute(select(Founder).order_by(Founder.display_name))).scalars().all()
    assert len(founders) >= 2
    late_joiner = founders[-1]
    for f in founders[:-1]:
        f.active_from = date(2026, 1, 1)
    late_joiner.active_from = date(2026, 12, 24)
    await db_session.commit()

    exp_acc = (
        await db_session.execute(select(Account).where(Account.classification == "EXPENSE"))
    ).scalars().first()
    assert exp_acc is not None

    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=f"DIR-{uuid.uuid4().hex[:6].upper()}",
        paid_by_founder_id=founders[0].id,
        expense_account_id=exp_acc.id,
        amount=Decimal("300.00"),
        vendor="Vendor",
        description="Earlier purchase",
        occurred_on=date(2026, 12, 13),
    )
    db_session.add(direct)
    await db_session.flush()

    event = await post_shared_event(
        db_session,
        kind=SharedEventKind.EXPENSE.value,
        amount=Decimal("300.00"),
        actor_founder_id=founders[0].id,
        ledger_account_id=exp_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description="Earlier expense",
        occurred_on=date(2026, 12, 13),
        split_method="EQUAL",
        journal_entry_number=f"JE-EARLY-{uuid.uuid4().hex[:6].upper()}",
    )
    await db_session.commit()

    entries = (
        await db_session.execute(
            select(SharedEventEntry).where(SharedEventEntry.event_id == event.id)
        )
    ).scalars().all()
    entry_founder_ids = {e.founder_id for e in entries}
    assert late_joiner.id not in entry_founder_ids
    assert len(entry_founder_ids) == len(founders) - 1
