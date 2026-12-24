"""Phase 3 API, atomicity, and PostgreSQL concurrency tests (API-01 through API-29).

Runs against the dedicated PostgreSQL test database (visioncraft_test).
"""
import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db
from app.core.security import get_password_hash
from app.main import app
from app.modules.accounting.ledger_service import LedgerService
from app.modules.accounting.models import Account, JournalEntry, JournalEntryLine
from app.modules.auth.models import User, UserRole
from app.modules.commercial.models import BusinessSetting, Invoice, InvoiceStatus, Order
from app.modules.founders.models import (
    CustomerPaymentReceipt,
    DirectExpense,
    Founder,
    FounderPersonalExpense,
    FounderSettlement,
    SharedEvent,
    SharedEventEntry,
    SharedEventKind,
)
from app.modules.founders.posting_service import get_founder_balances_cents
from app.seed import DEFAULT_PASSWORD, PARTNERS, STANDARD_COA

PG_TEST_URL = "postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_test"


@pytest_asyncio.fixture(scope="function")
async def pg_api_env():
    """Reset visioncraft_test rows, seed 4 founders + COA + customer, yield (client, session_factory)."""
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
            "business_settings",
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

        session.add(
            User(
                id=str(uuid.uuid4()),
                email="customer@example.com",
                password_hash=get_password_hash(DEFAULT_PASSWORD),
                full_name="Customer Test",
                role=UserRole.CUSTOMER.value,
            )
        )
        session.add(
            BusinessSetting(
                id=str(uuid.uuid4()),
                key="pcb_milling_rate_per_cm2",
                value="15.00",
                description="Rate",
                updated_by="Janitha",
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
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _login(client: AsyncClient, email: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _load_ids(factory):
    async with factory() as db:
        founders = {f.display_name: f.id for f in (await db.execute(select(Founder))).scalars().all()}
        accounts = {a.code: a.id for a in (await db.execute(select(Account))).scalars().all()}
        return founders, accounts


async def _seed_order(factory, total: str = "1000.00", order_type: str = "PCB_PRINTING", with_invoice: bool = True) -> tuple[str, str | None]:
    async with factory() as db:
        now = datetime.now(timezone.utc)
        oid = str(uuid.uuid4())
        order = Order(
            id=oid,
            order_number=f"ORD-T-{uuid.uuid4().hex[:6].upper()}",
            customer_name="Client",
            customer_email="client@example.com",
            order_type=order_type,
            status="QUEUED",
            payment_status="UNPAID",
            paid_amount_lkr=Decimal("0.00"),
            total_amount_lkr=Decimal(total),
            estimated_amount_lkr=Decimal(total),
            assigned_partner="Janitha",
            created_at=now,
        )
        db.add(order)
        inv_id = None
        if with_invoice:
            await db.flush()
            inv_id = str(uuid.uuid4())
            inv = Invoice(
                id=inv_id,
                invoice_number=f"INV-T-{uuid.uuid4().hex[:6].upper()}",
                order_id=oid,
                customer_name="Client",
                customer_email="client@example.com",
                subtotal_lkr=Decimal(total),
                discount_lkr=Decimal("0.00"),
                total_amount_lkr=Decimal(total),
                status=InvoiceStatus.ISSUED.value,
                issue_date=now,
                due_date=now + timedelta(days=14),
                created_by_partner="Janitha",
            )
            db.add(inv)
            await db.flush()
            order.invoice_id = inv_id
        await db.commit()
        return oid, inv_id


@pytest.mark.asyncio
async def test_api_01_to_08_expense_claim_lifecycle_and_concurrency(pg_api_env):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    h_b = await _login(client, "lalitha@visioncraft.lk")
    founders, accounts = await _load_ids(factory)

    # Atomicity: invalid split rolls back the expense row too (one transaction)
    r_bad = await client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={
            "vendor": "BadSplit",
            "category_account_id": accounts["5010"],
            "amount": "100.00",
            "description": "Should rollback",
            "split_method": "PERCENT",
            "split_inputs": {"basis_points": {"invalid": 5000}},
        },
    )
    assert r_bad.status_code in (400, 422)
    async with factory() as db:
        assert (await db.execute(select(func.count(FounderPersonalExpense.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 0

    # API-01: A submits 4,000 expense -> posts immediately in 1 transaction, balances move straight away
    r_sub = await client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "Shop", "category_account_id": accounts["5010"], "amount": "4000.00", "description": "PLA"},
    )
    assert r_sub.status_code == 201, r_sub.text
    created = r_sub.json()
    claim_id = created["id"]
    assert created["status"] == "POSTED"
    assert created["added_by_name"]
    assert created["voided_by_name"] is None
    async with factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 1
        bal = await get_founder_balances_cents(db)
        assert bal[founders["Janitha"]] == 300000
        assert bal[founders["Lalitha"]] == -100000
        assert bal[founders["Thakshila"]] == -100000
        assert bal[founders["Melanka"]] == -100000

    # API-02/03/05: Approve and Reject endpoints are removed (404)
    assert (await client.post(f"/api/v1/founders/expenses/{claim_id}/approve", headers=h_b)).status_code == 404
    assert (await client.post(f"/api/v1/founders/expenses/{claim_id}/reject", headers=h_b)).status_code == 404

    # API-08: Reimburse returns 410 Gone
    assert (
        await client.post(f"/api/v1/founders/expenses/{claim_id}/reimburse", headers=h_b)
    ).status_code == 410

    # Void requires a non-blank reason
    assert (
        await client.post(
            f"/api/v1/founders/expenses/{claim_id}/void",
            headers=h_b,
            json={"reason": "   "},
        )
    ).status_code == 422

    # API-06 & API-07: Concurrent voids -> exactly one 200 and one 409, balances restored to 0
    v1, v2 = await asyncio.gather(
        client.post(f"/api/v1/founders/expenses/{claim_id}/void", headers=h_b, json={"reason": "Entered wrong receipt"}),
        client.post(f"/api/v1/founders/expenses/{claim_id}/void", headers=h_b, json={"reason": "Entered wrong receipt"}),
    )
    assert sorted([v1.status_code, v2.status_code]) == [200, 409]
    ok_void = (v1 if v1.status_code == 200 else v2).json()
    assert ok_void["status"] == "VOIDED"
    assert ok_void["added_by_name"] == created["added_by_name"]
    assert ok_void["voided_by_name"]
    assert ok_void["voided_by_name"] != created["added_by_name"]
    assert ok_void["void_reason"] == "Entered wrong receipt"

    # List endpoint shows both who added and who voided the expense
    listed = (await client.get("/api/v1/founders/expenses", headers=h_a)).json()
    row = next(r for r in listed if r["id"] == claim_id)
    assert row["added_by_name"] == created["added_by_name"]
    assert row["voided_by_name"] == ok_void["voided_by_name"]
    assert row["void_reason"] == "Entered wrong receipt"

    async with factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 2
        assert all(v == 0 for v in (await get_founder_balances_cents(db)).values())


@pytest.mark.asyncio
async def test_api_09_10_27_direct_expense_and_linked_je_block(pg_api_env):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    founders, accounts = await _load_ids(factory)

    # API-09: missing payer -> 422
    assert (
        await client.post(
            "/api/v1/accounting/expenses/quick",
            headers=h_a,
            json={"expense_account_id": accounts["6010"], "amount": "4000.00", "vendor": "CEB", "description": "Bill"},
        )
    ).status_code == 422

    # API-10: direct expense paid by A -> A +3,000
    r_ok = await client.post(
        "/api/v1/accounting/expenses/quick",
        headers=h_a,
        json={
            "expense_account_id": accounts["6010"],
            "paid_by_founder_id": founders["Janitha"],
            "amount": "4000.00",
            "vendor": "CEB",
            "description": "Power bill",
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    je_id = r_ok.json()["id"]
    async with factory() as db:
        bal = await get_founder_balances_cents(db)
        assert bal[founders["Janitha"]] == 300000
        assert (await db.execute(select(func.count(DirectExpense.id)))).scalar_one() == 1

    # API-27: generic reversal of event-linked JE -> 409
    r_rev = await client.post(
        f"/api/v1/accounting/journal/{je_id}/reverse",
        headers=h_a,
        json={"reason": "Try bypass"},
    )
    assert r_rev.status_code == 409


@pytest.mark.asyncio
async def test_api_11_to_21_payments_idempotency_concurrency_and_void(pg_api_env):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    founders, _ = await _load_ids(factory)
    oid, inv_id = await _seed_order(factory, total="1000.00", order_type="PCB_PRINTING")

    # API-16: unknown/missing collector -> 422
    assert (
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "100.00"},
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "100.00", "collected_by_founder_id": "nonexistent"},
        )
    ).status_code == 422

    # API-15: invalid amounts -> 422
    for bad in ("0", "-5", "10.005"):
        assert (
            await client.post(
                f"/api/v1/commercial/orders/{oid}/record-payment",
                headers=h_a,
                json={"amount": bad, "collected_by_founder_id": founders["Janitha"]},
            )
        ).status_code == 422

    # API-14: overpayment -> 422
    assert (
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "1001.00", "collected_by_founder_id": founders["Janitha"]},
        )
    ).status_code == 422

    # API-11 & API-17 & API-18: idempotency key for 400.00
    idem_body = {
        "amount": "400.00",
        "collected_by_founder_id": founders["Lalitha"],
        "payment_method": "Cash",
        "received_on": "2026-12-24",
        "idempotency_key": "pay-key-1",
    }
    r1 = await client.post(f"/api/v1/commercial/orders/{oid}/record-payment", headers=h_a, json=idem_body)
    assert r1.status_code == 200 and r1.json()["payment_status"] == "PARTIALLY_PAID"
    r1_dup = await client.post(f"/api/v1/commercial/orders/{oid}/record-payment", headers=h_a, json=idem_body)
    assert r1_dup.status_code == 200
    async with factory() as db:
        assert (await db.execute(select(func.count(CustomerPaymentReceipt.id)))).scalar_one() == 1
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1

    # Same key, different amount -> 409
    assert (
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={**idem_body, "amount": "500.00"},
        )
    ).status_code == 409

    # API-12: remaining 600 -> PAID + invoice PAID + credited to 4020 PCB revenue
    r2 = await client.post(
        f"/api/v1/commercial/orders/{oid}/record-payment",
        headers=h_a,
        json={"amount": "600.00", "collected_by_founder_id": founders["Lalitha"], "payment_method": "Bank Transfer"},
    )
    assert r2.status_code == 200 and r2.json()["payment_status"] == "PAID"
    async with factory() as db:
        inv = (await db.execute(select(Invoice).where(Invoice.id == inv_id))).scalar_one()
        assert inv.status == InvoiceStatus.PAID.value
        rev_4020 = (await db.execute(select(Account).where(Account.code == "4020"))).scalar_one()
        assert rev_4020.current_balance == Decimal("1000.00")

    # API-13: extra 1 -> 400
    assert (
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "1.00", "collected_by_founder_id": founders["Lalitha"]},
        )
    ).status_code == 400

    # API-20 & API-21: void one receipt -> invoice drops to ISSUED, pay again works without double count
    receipts = (await client.get(f"/api/v1/commercial/orders/{oid}/payments", headers=h_a)).json()
    rcpt_600 = next(r for r in receipts if Decimal(r["amount"]) == Decimal("600.00"))
    rv = await client.post(
        f"/api/v1/commercial/payments/{rcpt_600['id']}/void",
        headers=h_a,
        json={"reason": "Bounced transfer"},
    )
    assert rv.status_code == 200
    assert rv.json()["payment_status"] == "PARTIALLY_PAID"
    assert Decimal(rv.json()["paid_amount_lkr"]) == Decimal("400.00")
    async with factory() as db:
        inv = (await db.execute(select(Invoice).where(Invoice.id == inv_id))).scalar_one()
        assert inv.status == InvoiceStatus.ISSUED.value
        rev_4020 = (await db.execute(select(Account).where(Account.code == "4020"))).scalar_one()
        assert rev_4020.current_balance == Decimal("400.00")

    r3 = await client.post(
        f"/api/v1/commercial/orders/{oid}/record-payment",
        headers=h_a,
        json={"amount": "600.00", "collected_by_founder_id": founders["Lalitha"], "payment_method": "Cash"},
    )
    assert r3.status_code == 200 and r3.json()["payment_status"] == "PAID"
    async with factory() as db:
        rev_4020 = (await db.execute(select(Account).where(Account.code == "4020"))).scalar_one()
        assert rev_4020.current_balance == Decimal("1000.00")


@pytest.mark.asyncio
async def test_api_19_concurrent_payments_on_postgres(pg_api_env):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    founders, _ = await _load_ids(factory)
    oid, _ = await _seed_order(factory, total="1000.00", order_type="3D_PRINTING")

    p1, p2 = await asyncio.gather(
        client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "600.00", "collected_by_founder_id": founders["Janitha"], "payment_method": "Cash"},
        ),
        client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "600.00", "collected_by_founder_id": founders["Lalitha"], "payment_method": "Cash"},
        ),
    )
    statuses = sorted([p1.status_code, p2.status_code])
    assert statuses == [200, 422], f"Expected [200, 422], got {statuses}: {p1.text} | {p2.text}"

    async with factory() as db:
        assert (await db.execute(select(func.count(CustomerPaymentReceipt.id)))).scalar_one() == 1
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        order = (await db.execute(select(Order).where(Order.id == oid))).scalar_one()
        assert order.paid_amount_lkr == Decimal("600.00")
        assert order.payment_status == "PARTIALLY_PAID"


@pytest.mark.asyncio
async def test_api_22_to_25_28_29_settlements_late_joiner_and_auth(pg_api_env):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    h_b = await _login(client, "lalitha@visioncraft.lk")
    h_c = await _login(client, "thakshila@visioncraft.lk")
    h_cust = await _login(client, "customer@example.com")
    founders, accounts = await _load_ids(factory)

    # API-25: self-settlement -> 422
    assert (
        await client.post(
            "/api/v1/founders/settlements",
            headers=h_a,
            json={"from_founder_id": founders["Janitha"], "to_founder_id": founders["Janitha"], "amount_lkr": "100.00", "description": "Self"},
        )
    ).status_code == 422

    # API-22: create settlement (even passing confirmed=True) -> stays PENDING, no event
    r_s = await client.post(
        "/api/v1/founders/settlements",
        headers=h_a,
        json={
            "from_founder_id": founders["Janitha"],
            "to_founder_id": founders["Lalitha"],
            "amount_lkr": "1500.00",
            "description": "Settle balance",
            "confirmed": True,
        },
    )
    assert r_s.status_code == 201 and r_s.json()["status"] == "PENDING"
    sid = r_s.json()["id"]
    async with factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 0

    # API-23: sender (A) and third founder (C) cannot confirm -> 403
    assert (await client.post(f"/api/v1/founders/settlements/{sid}/confirm", headers=h_a)).status_code == 403
    assert (await client.post(f"/api/v1/founders/settlements/{sid}/confirm", headers=h_c)).status_code == 403

    # API-24: recipient (B) confirms twice -> single TRANSFER event
    assert (await client.post(f"/api/v1/founders/settlements/{sid}/confirm", headers=h_b)).status_code == 200
    assert (await client.post(f"/api/v1/founders/settlements/{sid}/confirm", headers=h_b)).status_code == 200
    async with factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        bal = await get_founder_balances_cents(db)
        assert bal[founders["Janitha"]] == 150000
        assert bal[founders["Lalitha"]] == -150000

    # API-28: add 5th founder -> old events untouched, new founder at 0
    async with factory() as db:
        u5 = User(id=str(uuid.uuid4()), email="fifth@visioncraft.lk", password_hash=get_password_hash(DEFAULT_PASSWORD), full_name="Fifth", role=UserRole.FOUNDER.value)
        db.add(u5)
        await db.flush()
        f5 = Founder(
            id=str(uuid.uuid4()),
            user_id=u5.id,
            display_name="Fifth",
            ownership_percentage=Decimal("0.00"),
            profit_share_percentage=Decimal("0.00"),
            capital_account_id=accounts["3011"],
            drawings_account_id=accounts["3021"],
            payable_account_id=accounts["2051"],
            active_from=date(2026, 12, 24),
            is_active=True,
        )
        db.add(f5)
        await db.commit()
        bal5 = await get_founder_balances_cents(db)
        assert bal5[f5.id] == 0
        assert bal5[founders["Janitha"]] == 150000

    # API-29: unauthenticated / customer denied on write endpoints
    assert (await client.post("/api/v1/founders/expenses", json={})).status_code in (401, 403)
    assert (await client.post("/api/v1/founders/expenses", headers=h_cust, json={"vendor": "X", "category_account_id": accounts["5010"], "amount": "10.00", "description": "no"})).status_code == 403
    assert (await client.post("/api/v1/accounting/expenses/quick", headers=h_cust, json={"expense_account_id": accounts["6010"], "paid_by_founder_id": founders["Janitha"], "amount": "10.00", "vendor": "X", "description": "no"})).status_code == 403


@pytest.mark.asyncio
async def test_api_26_atomicity_when_je_fails_during_payment(pg_api_env, monkeypatch):
    client, factory = pg_api_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    founders, _ = await _load_ids(factory)
    oid, _ = await _seed_order(factory, total="1000.00", order_type="ENGINEERING")

    async def boom(*args, **kwargs):
        raise RuntimeError("Forced JE failure")

    monkeypatch.setattr(LedgerService, "post_journal_entry", boom)

    with pytest.raises(RuntimeError, match="Forced JE failure"):
        await client.post(
            f"/api/v1/commercial/orders/{oid}/record-payment",
            headers=h_a,
            json={"amount": "500.00", "collected_by_founder_id": founders["Janitha"], "payment_method": "Cash"},
        )

    async with factory() as db:
        assert (await db.execute(select(func.count(CustomerPaymentReceipt.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 0
        order = (await db.execute(select(Order).where(Order.id == oid))).scalar_one()
        assert order.paid_amount_lkr == Decimal("0.00")
        assert order.payment_status == "UNPAID"
