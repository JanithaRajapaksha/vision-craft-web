"""Tests for founder-only backup & reset of accounting and founder transactions."""
from __future__ import annotations

import gzip
import json
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import create_access_token, get_password_hash
from app.modules.accounting.models import Account, JournalEntry, JournalEntryLine
from app.modules.auth.models import User, UserRole
from app.modules.commercial.models import Order, PaymentStatus
from app.modules.founders.models import (
    DirectExpense,
    Founder,
    SharedEvent,
    SharedEventEntry,
)
from app.modules.founders.posting_service import post_shared_event
from app.modules.founders.models import SharedEventKind


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(data={"sub": user.id, "role": user.role, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_reset_transactions_requires_founder_role(
    async_client: AsyncClient, db_session: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "STORAGE_LOCAL_ROOT", str(tmp_path))

    accountant = User(
        email="acc@visioncraft.lk",
        password_hash=get_password_hash("Pass123!"),
        full_name="Test Accountant",
        role=UserRole.ACCOUNTANT.value,
    )
    db_session.add(accountant)
    await db_session.commit()

    res = await async_client.post(
        "/api/v1/accounting/transactions/reset",
        json={"confirmation": "RESET", "reset_order_payments": True},
        headers=_auth_header(accountant),
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_reset_transactions_requires_exact_confirmation(
    async_client: AsyncClient, db_session: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "STORAGE_LOCAL_ROOT", str(tmp_path))
    founder_user = (
        await db_session.execute(select(User).where(User.role == UserRole.FOUNDER.value))
    ).scalars().first()
    assert founder_user is not None

    res = await async_client.post(
        "/api/v1/accounting/transactions/reset",
        json={"confirmation": "NOPE", "reset_order_payments": True},
        headers=_auth_header(founder_user),
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_backup_and_reset_transactions_flow(
    async_client: AsyncClient, db_session: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "STORAGE_LOCAL_ROOT", str(tmp_path))

    founder = (await db_session.execute(select(Founder))).scalars().first()
    assert founder is not None
    founder_user = (
        await db_session.execute(select(User).where(User.id == founder.user_id))
    ).scalar_one()
    exp_acc = (
        await db_session.execute(select(Account).where(Account.classification == "EXPENSE"))
    ).scalars().first()
    assert exp_acc is not None

    # Create a direct expense + shared event + journal entry
    direct = DirectExpense(
        id=str(uuid.uuid4()),
        expense_number=f"DIR-{uuid.uuid4().hex[:6].upper()}",
        paid_by_founder_id=founder.id,
        expense_account_id=exp_acc.id,
        amount=Decimal("1000.00"),
        vendor="Test Vendor",
        description="Filament purchase",
        occurred_on=date.today(),
    )
    db_session.add(direct)
    await db_session.flush()

    await post_shared_event(
        db_session,
        kind=SharedEventKind.EXPENSE.value,
        amount=Decimal("1000.00"),
        actor_founder_id=founder.id,
        ledger_account_id=exp_acc.id,
        source_type="DIRECT_EXPENSE",
        source_id=direct.id,
        description="Test expense",
        occurred_on=date.today(),
        split_method="EQUAL",
        created_by=founder_user.id,
        journal_entry_number=f"JE-TEST-{uuid.uuid4().hex[:6].upper()}",
    )

    # Create a paid order
    order = Order(
        id=str(uuid.uuid4()),
        order_number=f"ORD-{uuid.uuid4().hex[:6].upper()}",
        customer_name="Test Customer",
        total_amount_lkr=Decimal("500.00"),
        payment_status=PaymentStatus.PAID.value,
        paid_amount_lkr=Decimal("500.00"),
        payment_method="Cash",
        payment_collected_by=founder.display_name,
        paid_at=datetime.now(timezone.utc),
    )
    db_session.add(order)
    order_id = order.id
    await db_session.commit()

    founder_headers = _auth_header(founder_user)

    # Execute backup + reset
    res = await async_client.post(
        "/api/v1/accounting/transactions/reset",
        json={"confirmation": "RESET", "reset_order_payments": True},
        headers=founder_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["backup_filename"].endswith(".json.gz")
    assert data["backup_size_bytes"] > 0
    assert data["cleared_tables"]["journal_entries"] == 1
    assert data["cleared_tables"]["shared_events"] == 1
    assert data["cleared_tables"]["direct_expenses"] == 1
    assert data["orders_payment_reset"] == 1

    # Verify backup file contents
    backup_path = tmp_path / "backups" / data["backup_filename"]
    assert backup_path.exists()
    with gzip.open(backup_path, "rb") as fh:
        backup_payload = json.loads(fh.read().decode("utf-8"))
    assert len(backup_payload["tables"]["journal_entries"]) == 1
    assert len(backup_payload["tables"]["direct_expenses"]) == 1
    assert len(backup_payload["tables"]["orders"]) == 1

    # Verify DB is cleared and master tables remain (expire cached ORM objects after raw SQL reset)
    db_session.expire_all()
    assert (await db_session.execute(select(JournalEntry))).scalars().all() == []
    assert (await db_session.execute(select(JournalEntryLine))).scalars().all() == []
    assert (await db_session.execute(select(SharedEvent))).scalars().all() == []
    assert (await db_session.execute(select(SharedEventEntry))).scalars().all() == []
    assert (await db_session.execute(select(DirectExpense))).scalars().all() == []

    # Account balances zeroed, accounts preserved
    accounts = (await db_session.execute(select(Account))).scalars().all()
    assert len(accounts) > 0
    assert all(a.current_balance == Decimal("0.00") for a in accounts)

    # Order kept, payment reset
    refreshed_order = (await db_session.execute(select(Order).where(Order.id == order_id))).scalar_one()
    assert refreshed_order.payment_status == PaymentStatus.UNPAID.value
    assert refreshed_order.paid_amount_lkr == Decimal("0.00")
    assert refreshed_order.payment_method is None

    # List & download backup
    list_res = await async_client.get(
        "/api/v1/accounting/transactions/backups",
        headers=founder_headers,
    )
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 1
    assert items[0]["filename"] == data["backup_filename"]

    dl_res = await async_client.get(
        f"/api/v1/accounting/transactions/backups/{data['backup_filename']}",
        headers=founder_headers,
    )
    assert dl_res.status_code == 200
    assert len(dl_res.content) == data["backup_size_bytes"]

    # Path traversal blocked
    bad_res = await async_client.get(
        "/api/v1/accounting/transactions/backups/..%2F..%2Fetc%2Fpasswd",
        headers=founder_headers,
    )
    assert bad_res.status_code in (400, 404)
