"""Tests for standalone direct customer payments (without order), idempotency, activity labels, and voiding."""
from datetime import date
from decimal import Decimal
import uuid

from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.core.database import get_db
from app.core.security import get_password_hash
from app.main import app
from app.modules.accounting.models import Account, JournalEntryLine
from app.modules.auth.models import User, UserRole
from app.modules.founders.models import Founder, SharedEvent
from app.seed import DEFAULT_PASSWORD, PARTNERS, STANDARD_COA

PG_TEST_URL = "postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_test"


@pytest_asyncio.fixture(scope="function")
async def pg_direct_pay_env(monkeypatch):
    monkeypatch.setattr(settings, "USE_SHARED_EVENTS_LEDGER", True)
    engine = create_async_engine(PG_TEST_URL, poolclass=NullPool)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)

    async with factory() as session:
        for table in (
            "shared_event_entries",
            "shared_events",
            "direct_expenses",
            "customer_payment_receipts",
            "founder_settlements",
            "founder_withdrawals",
            "founder_contributions",
            "founder_profit_shares",
            "profit_distribution_runs",
            "founder_personal_expenses",
            "journal_entry_lines",
            "journal_entries",
            "invoices",
            "order_items",
            "orders",
            "quotation_items",
            "quotations",
            "founders",
            "audit_logs",
            "users",
            "accounts",
        ):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.execute(text("ALTER SEQUENCE shared_events_seq RESTART WITH 1"))

        acc_map: dict[str, Account] = {}
        for code, name, classification in STANDARD_COA:
            acc = Account(
                id=str(uuid.uuid4()),
                code=code,
                name=name,
                classification=classification,
                current_balance=Decimal("0.00"),
            )
            session.add(acc)
            await session.flush()
            acc_map[code] = acc

        for p in PARTNERS:
            u = User(
                id=str(uuid.uuid4()),
                email=p["email"],
                password_hash=get_password_hash(DEFAULT_PASSWORD),
                full_name=p["name"],
                role=UserRole.FOUNDER.value,
            )
            session.add(u)
            await session.flush()
            session.add(
                Founder(
                    id=str(uuid.uuid4()),
                    user_id=u.id,
                    display_name=p["name"],
                    ownership_percentage=Decimal("25.00"),
                    profit_share_percentage=Decimal("25.00"),
                    capital_account_id=acc_map[p["capital_code"]].id,
                    drawings_account_id=acc_map[p["drawings_code"]].id,
                    payable_account_id=acc_map[p["payable_code"]].id,
                    active_from=date(2026, 1, 1),
                    is_active=True,
                )
            )
        await session.commit()

    async def override_get_db():
        async with factory() as db:
            try:
                yield db
            except Exception:
                await db.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _login(client: AsyncClient, email: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _load_founders(factory):
    async with factory() as db:
        return {f.display_name: f.id for f in (await db.execute(select(Founder))).scalars().all()}


@pytest.mark.asyncio
async def test_direct_payment_posts_revenue_dedupes_activity_and_voids(pg_direct_pay_env):
    client, factory = pg_direct_pay_env
    h_janitha = await _login(client, "janitha@visioncraft.lk")
    h_lalitha = await _login(client, "lalitha@visioncraft.lk")
    founders = await _load_founders(factory)

    payload = {
        "customer_name": "Nimal Perera",
        "description": "Quick PCB mill",
        "service_type": "PCB_PRINTING",
        "amount": "2000.00",
        "payment_method": "Cash",
        "collected_by_founder_id": founders["Lalitha"],
        "idempotency_key": "direct-key-1",
    }

    # Janitha records payment that Lalitha collected
    r1 = await client.post("/api/v1/commercial/payments/direct", headers=h_janitha, json=payload)
    assert r1.status_code == 201, r1.text
    rcpt = r1.json()
    assert rcpt["order_id"] is None
    assert rcpt["collected_by_name"] == "Lalitha"
    assert rcpt["recorded_by_name"] == "Janitha"

    # Duplicate key with identical body returns same receipt and does not create a second event
    r_dup = await client.post("/api/v1/commercial/payments/direct", headers=h_janitha, json=payload)
    assert r_dup.status_code in (200, 201)
    assert r_dup.json()["id"] == rcpt["id"]

    # Duplicate key with different body returns 409
    bad_dup = dict(payload, amount="2500.00")
    assert (
        await client.post("/api/v1/commercial/payments/direct", headers=h_janitha, json=bad_dup)
    ).status_code == 409

    # Posted to revenue account 4020 (PCB_PRINTING) with exactly 1 INCOME event
    async with factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        rev_acc = (await db.execute(select(Account).where(Account.code == "4020"))).scalar_one()
        credited = (
            await db.execute(
                select(func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0.00"))).where(
                    JournalEntryLine.account_id == rev_acc.id
                )
            )
        ).scalar_one()
        assert Decimal(str(credited)) == Decimal("2000.00")

    # Activity label shows "[Name] received Rs. X from [Customer]"
    s_janitha = (await client.get("/api/v1/founders/my-summary", headers=h_janitha)).json()
    assert s_janitha["activity"][0]["title"] == "Lalitha received Rs. 2,000.00 from Nimal Perera"
    assert s_janitha["activity"][0]["label"] == "you lent"
    assert Decimal(s_janitha["activity"][0]["my_amount_lkr"]) == Decimal("500.00")

    s_lalitha = (await client.get("/api/v1/founders/my-summary", headers=h_lalitha)).json()
    assert s_lalitha["activity"][0]["label"] == "you borrowed"
    assert Decimal(s_lalitha["activity"][0]["my_amount_lkr"]) == Decimal("1500.00")

    # Blank void reason rejected (422)
    assert (
        await client.post(
            f"/api/v1/commercial/payments/direct/{rcpt['id']}/void",
            headers=h_janitha,
            json={"reason": "   "},
        )
    ).status_code == 422

    # Void restores balances to 0 and records voided_by_name
    r_void = await client.post(
        f"/api/v1/commercial/payments/direct/{rcpt['id']}/void",
        headers=h_janitha,
        json={"reason": "Entered wrong amount"},
    )
    assert r_void.status_code == 200, r_void.text
    assert r_void.json()["voided_by_name"] == "Janitha"
    assert r_void.json()["void_reason"] == "Entered wrong amount"

    # Double void rejected (409)
    assert (
        await client.post(
            f"/api/v1/commercial/payments/direct/{rcpt['id']}/void",
            headers=h_janitha,
            json={"reason": "Duplicate void"},
        )
    ).status_code == 409

    # Balances back to 0.00
    s_after = (await client.get("/api/v1/founders/my-summary", headers=h_janitha)).json()
    assert Decimal(s_after["net_balance_lkr"]) == Decimal("0.00")
    assert s_after["activity"][0]["is_reversal"] is True
    assert s_after["activity"][0]["title"].startswith("Voided: Lalitha received Rs. 2,000.00 from Nimal Perera")
