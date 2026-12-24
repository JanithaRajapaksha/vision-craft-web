"""Phase 4 tests: shared-events overview, income/expense report (REP-01..06), and reconciliation (REC-01..02)."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import random
import uuid

from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.core.database import get_db
from app.core.security import get_password_hash
from app.main import app
from app.modules.accounting.models import Account
from app.modules.auth.models import User, UserRole
from app.modules.commercial.models import Invoice, InvoiceStatus, Order
from app.modules.founders.models import (
    ExpenseClaimStatus,
    Founder,
    FounderPersonalExpense,
    SharedEvent,
    SharedEventKind,
)
from app.modules.founders.posting_service import post_shared_event, reverse_shared_event, to_colombo_date, today_colombo
from app.seed import DEFAULT_PASSWORD, PARTNERS, STANDARD_COA

PG_TEST_URL = "postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_test"


@pytest_asyncio.fixture(scope="function")
async def pg_phase4_env(monkeypatch):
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


async def _load_ids(factory):
    async with factory() as db:
        founders = {f.display_name: f.id for f in (await db.execute(select(Founder))).scalars().all()}
        accounts = {a.code: a.id for a in (await db.execute(select(Account))).scalars().all()}
        return founders, accounts


@pytest.mark.asyncio
async def test_rep_01_to_06_reports_and_colombo_dates(pg_phase4_env):
    client, factory = pg_phase4_env
    h_a = await _login(client, "janitha@visioncraft.lk")
    h_b = await _login(client, "lalitha@visioncraft.lk")
    founders, accounts = await _load_ids(factory)
    today = today_colombo()

    # REP-02: 00:30 Asia/Colombo (19:00 UTC previous day) maps to Colombo date and is bucketed there in API
    utc_dt = datetime(2026, 12, 23, 19, 0, tzinfo=timezone.utc)
    assert to_colombo_date(utc_dt) == date(2026, 12, 24)
    colombo_date = to_colombo_date(utc_dt)

    async with factory() as db:
        # Income event occurring at 00:30 Colombo on 2026-12-24 (from 19:00 UTC Dec 23)
        await post_shared_event(
            db, kind=SharedEventKind.INCOME.value, amount=Decimal("250.00"),
            actor_founder_id=founders["Janitha"], ledger_account_id=accounts["4010"],
            source_type="PAYMENT_RECEIPT", source_id="rcpt-colombo-0030", description="00:30 Colombo payment",
            occurred_on=colombo_date,
        )
        # REP-04: Unpaid invoice and legacy SUBMITTED claim must NOT appear in income/expense reports
        now_utc = datetime.now(timezone.utc)
        db.add(Invoice(
            id=str(uuid.uuid4()),
            invoice_number="INV-UNPAID-REP04",
            customer_name="Unpaid Client",
            subtotal_lkr=Decimal("9000.00"),
            total_amount_lkr=Decimal("9000.00"),
            status=InvoiceStatus.ISSUED.value,
            issue_date=now_utc,
            due_date=now_utc + timedelta(days=7),
        ))
        db.add(FounderPersonalExpense(
            id=str(uuid.uuid4()),
            expense_number="FEXP-LEGACY-REP04",
            founder_id=founders["Janitha"],
            purchase_date=today,
            vendor="Legacy Vendor",
            category_account_id=accounts["5010"],
            amount=Decimal("4321.00"),
            description="Legacy unapproved claim",
            status=ExpenseClaimStatus.SUBMITTED.value,
        ))
        # Event at today-6 (included in weekly)
        await post_shared_event(
            db, kind=SharedEventKind.EXPENSE.value, amount=Decimal("100.00"),
            actor_founder_id=founders["Janitha"], ledger_account_id=accounts["6010"],
            source_type="DIRECT_EXPENSE", source_id="d-6", description="Day -6",
            occurred_on=today - timedelta(days=6),
        )
        # Event at today-7 (excluded from weekly)
        await post_shared_event(
            db, kind=SharedEventKind.EXPENSE.value, amount=Decimal("200.00"),
            actor_founder_id=founders["Janitha"], ledger_account_id=accounts["6010"],
            source_type="DIRECT_EXPENSE", source_id="d-7", description="Day -7",
            occurred_on=today - timedelta(days=7),
        )
        # REP-05: Expense in prior month reversed today -> prior month stays unchanged
        ev_old = await post_shared_event(
            db, kind=SharedEventKind.EXPENSE.value, amount=Decimal("500.00"),
            actor_founder_id=founders["Janitha"], ledger_account_id=accounts["5010"],
            source_type="DIRECT_EXPENSE", source_id="d-old-month", description="Last month",
            occurred_on=date(2026, 11, 15),
        )
        await reverse_shared_event(db, original_event_id=ev_old.id, reason="Refunded in Dec", occurred_on=today)

        # REP-03: Transfer excluded from income/expenses
        await post_shared_event(
            db, kind=SharedEventKind.TRANSFER.value, amount=Decimal("999.00"),
            actor_founder_id=founders["Janitha"], counterparty_founder_id=founders["Lalitha"],
            source_type="SETTLEMENT", source_id="s-1", description="Transfer",
            occurred_on=today,
        )
        await db.commit()

    # REP-01: weekly includes today-6 (100) minus today's reversal (-500) => -400; excludes today-7 (200)
    # REP-02: if today is 2026-12-24, 250.00 income appears on 2026-12-24, NOT 2026-12-23
    dec23 = (await client.get("/api/v1/accounting/income-expenses?period=custom&start_date=2026-12-23&end_date=2026-12-23", headers=h_a)).json()
    assert Decimal(dec23["total_income_lkr"]) == Decimal("0.00")
    dec24 = (await client.get("/api/v1/accounting/income-expenses?period=custom&start_date=2026-12-24&end_date=2026-12-24", headers=h_a)).json()
    assert Decimal(dec24["total_income_lkr"]) == Decimal("250.00")

    w = (await client.get("/api/v1/accounting/income-expenses?period=weekly", headers=h_a)).json()
    assert Decimal(w["total_expenses_lkr"]) == Decimal("-400.00")
    expected_w_inc = Decimal("250.00") if (today - timedelta(days=6)) <= colombo_date <= today else Decimal("0.00")
    assert Decimal(w["total_income_lkr"]) == expected_w_inc

    # REP-05: November 2026 still shows 500.00 untouched
    nov = (await client.get("/api/v1/accounting/income-expenses?period=custom&start_date=2026-11-01&end_date=2026-11-30", headers=h_a)).json()
    assert Decimal(nov["total_expenses_lkr"]) == Decimal("500.00")

    # Custom invalid range start > end -> 422
    bad_custom = await client.get("/api/v1/accounting/income-expenses?period=custom&start_date=2026-12-31&end_date=2026-12-01", headers=h_a)
    assert bad_custom.status_code == 422

    # REP-04 & REP-06: submitted expense + direct expense each counted once immediately
    exp = await client.post(
        "/api/v1/founders/expenses", headers=h_a,
        json={"vendor": "Immediate", "category_account_id": accounts["5010"], "amount": "777.00", "description": "Immediate"},
    )
    assert exp.status_code == 201
    assert exp.json()["status"] == "POSTED"
    await client.post(
        "/api/v1/accounting/expenses/quick", headers=h_a,
        json={"expense_account_id": accounts["1050"], "paid_by_founder_id": founders["Janitha"], "amount": "300.00", "vendor": "Stock", "description": "Asset expense"},
    )
    day_rep = (await client.get("/api/v1/accounting/income-expenses?period=daily", headers=h_a)).json()
    # -500 (reversal today) + 777 (immediate expense) + 300 (direct asset expense) = 577.00
    assert Decimal(day_rep["total_expenses_lkr"]) == Decimal("577.00")


@pytest.mark.asyncio
async def test_rec_01_and_02_random_api_sequence_reconciles(pg_phase4_env):
    client, factory = pg_phase4_env
    h_map = {
        "Janitha": await _login(client, "janitha@visioncraft.lk"),
        "Lalitha": await _login(client, "lalitha@visioncraft.lk"),
        "Thakshila": await _login(client, "thakshila@visioncraft.lk"),
        "Melanka": await _login(client, "melanka@visioncraft.lk"),
    }
    founders, accounts = await _load_ids(factory)
    names = list(founders.keys())
    rng = random.Random(12345)
    voidable_expense_ids: list[str] = []

    for i in range(18):
        choices = ["direct_exp", "expense", "payment", "settlement"]
        if voidable_expense_ids:
            choices.append("expense_void")
        action = rng.choice(choices)
        amt = f"{rng.randint(100, 50000) / 100:.2f}"
        if action == "direct_exp":
            payer = rng.choice(names)
            acc = rng.choice(["5010", "6010", "1050"])
            r = await client.post(
                "/api/v1/accounting/expenses/quick",
                headers=h_map[payer],
                json={"expense_account_id": accounts[acc], "paid_by_founder_id": founders[payer], "amount": amt, "vendor": f"V{i}", "description": f"D{i}"},
            )
            assert r.status_code == 201
        elif action == "expense":
            payer = rng.choice(names)
            c = await client.post(
                "/api/v1/founders/expenses",
                headers=h_map[payer],
                json={"vendor": f"C{i}", "category_account_id": accounts["5010"], "amount": amt, "description": f"Expense {i}"},
            )
            assert c.status_code == 201
            assert c.json()["status"] == "POSTED"
            voidable_expense_ids.append(c.json()["id"])
        elif action == "expense_void":
            eid = voidable_expense_ids.pop(0)
            voider = rng.choice(names)
            v = await client.post(
                f"/api/v1/founders/expenses/{eid}/void",
                headers=h_map[voider],
                json={"reason": f"Void in fuzz {i}"},
            )
            assert v.status_code == 200
            assert v.json()["status"] == "VOIDED"
        elif action == "payment":
            collector = rng.choice(names)
            async with factory() as db:
                oid = str(uuid.uuid4())
                db.add(Order(
                    id=oid, order_number=f"ORD-R-{i}", customer_name="C",
                    order_type=rng.choice(["3D_PRINTING", "PCB_PRINTING", "ENGINEERING", "MIXED"]),
                    status="QUEUED", payment_status="UNPAID",
                    paid_amount_lkr=Decimal("0.00"), total_amount_lkr=Decimal(amt),
                    estimated_amount_lkr=Decimal(amt), assigned_partner=collector,
                    created_at=datetime.now(timezone.utc),
                ))
                await db.commit()
            p = await client.post(
                f"/api/v1/commercial/orders/{oid}/record-payment",
                headers=h_map[collector],
                json={"amount": amt, "collected_by_founder_id": founders[collector], "payment_method": rng.choice(["Cash", "Bank Transfer"])},
            )
            assert p.status_code == 200
        else:
            sender, recip = rng.sample(names, 2)
            s = await client.post(
                "/api/v1/founders/settlements",
                headers=h_map[sender],
                json={"from_founder_id": founders[sender], "to_founder_id": founders[recip], "amount_lkr": amt, "description": f"S{i}"},
            )
            assert s.status_code == 201
            cf = await client.post(f"/api/v1/founders/settlements/{s.json()['id']}/confirm", headers=h_map[recip])
            assert cf.status_code == 200

    # Verify overview + reconciliation endpoint
    ov = (await client.get("/api/v1/founders/overview", headers=h_map["Janitha"])).json()
    assert ov["use_shared_events"] is True
    assert sum(Decimal(p["net_balance_lkr"]) for p in ov["positions"]) == Decimal("0.00")

    recon = (await client.get("/api/v1/accounting/reconciliation", headers=h_map["Janitha"])).json()
    assert recon["is_reconciled"] is True, recon
    assert recon["ledger_balanced"] is True
    assert Decimal(recon["sum_balances_lkr"]) == Decimal("0.00")
    assert all(Decimal(row["difference_lkr"]) == Decimal("0.00") for row in recon["founders"])


@pytest.mark.asyncio
async def test_reconciliation_reports_mismatch_and_blocks_non_admin(pg_phase4_env):
    client, factory = pg_phase4_env
    h_f = await _login(client, "janitha@visioncraft.lk")

    # Non-founder customer is blocked (403)
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "recon-cust@example.com", "password": "CustomerPassword123!", "full_name": "Cust"},
    )
    assert reg.status_code in (200, 201)
    c_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "recon-cust@example.com", "password": "CustomerPassword123!"},
    )
    assert (
        await client.get(
            "/api/v1/accounting/reconciliation",
            headers={"Authorization": f"Bearer {c_login.json()['access_token']}"},
        )
    ).status_code == 403

    # Corrupt Janitha's current account balance by +12.34 -> reconciliation must report exact diff
    async with factory() as db:
        j = (await db.execute(select(Founder).where(Founder.display_name == "Janitha"))).scalar_one()
        acc = (await db.execute(select(Account).where(Account.id == j.payable_account_id))).scalar_one()
        acc.current_balance = Decimal("12.34")
        await db.commit()

    recon = (await client.get("/api/v1/accounting/reconciliation", headers=h_f)).json()
    assert recon["is_reconciled"] is False
    j_row = next(r for r in recon["founders"] if r["display_name"] == "Janitha")
    assert Decimal(j_row["difference_lkr"]) == Decimal("-12.34")
