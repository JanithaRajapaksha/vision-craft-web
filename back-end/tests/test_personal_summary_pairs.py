"""Tests for pair-by-pair personal balances and activity feed (/api/v1/founders/my-summary)."""
from datetime import date, datetime, timezone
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
from app.modules.commercial.models import Order
from app.modules.founders.models import Founder
from app.seed import DEFAULT_PASSWORD, PARTNERS, STANDARD_COA

PG_TEST_URL = "postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_test"


@pytest_asyncio.fixture(scope="function")
async def pg_summary_env(monkeypatch):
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


async def _assert_pair_invariants(client: AsyncClient, h_map: dict[str, dict[str, str]]):
    summaries = {}
    for name, headers in h_map.items():
        res = await client.get("/api/v1/founders/my-summary", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["display_name"] == name
        pair_sum = sum((Decimal(p["amount_lkr"]) for p in data["pair_balances"]), Decimal("0.00"))
        assert pair_sum == Decimal(data["pair_sum_lkr"])
        assert pair_sum == Decimal(data["net_balance_lkr"]), (
            f"{name}: pair_sum={pair_sum} != net={data['net_balance_lkr']}"
        )
        assert all(Decimal(p["amount_lkr"]) != Decimal("0.00") for p in data["pair_balances"])
        summaries[name] = data

    # Antisymmetry: pair[a][b] == -pair[b][a]
    names = list(h_map.keys())
    for a in names:
        map_a = {p["display_name"]: Decimal(p["amount_lkr"]) for p in summaries[a]["pair_balances"]}
        for b in names:
            if a == b:
                continue
            map_b = {p["display_name"]: Decimal(p["amount_lkr"]) for p in summaries[b]["pair_balances"]}
            assert map_a.get(b, Decimal("0.00")) == -map_b.get(a, Decimal("0.00"))

    return summaries


@pytest.mark.asyncio
async def test_personal_summary_expense_income_settlement_and_void(pg_summary_env):
    client, factory = pg_summary_env
    h_map = {
        "Janitha": await _login(client, "janitha@visioncraft.lk"),
        "Lalitha": await _login(client, "lalitha@visioncraft.lk"),
        "Thakshila": await _login(client, "thakshila@visioncraft.lk"),
        "Melanka": await _login(client, "melanka@visioncraft.lk"),
    }
    founders, accounts = await _load_ids(factory)

    # 1. Empty state
    s0 = await _assert_pair_invariants(client, h_map)
    assert s0["Janitha"]["headline"] == "You are settled up"
    assert s0["Janitha"]["pair_balances"] == []
    assert s0["Janitha"]["activity"] == []

    # 2. Janitha pays 4,000 expense split equally among 4 -> others each owe Janitha Rs. 1,000
    r_exp = await client.post(
        "/api/v1/founders/expenses",
        headers=h_map["Janitha"],
        json={"vendor": "PLA Store", "category_account_id": accounts["5010"], "amount": "4000.00", "description": "Spools"},
    )
    assert r_exp.status_code == 201
    exp_id = r_exp.json()["id"]

    s1 = await _assert_pair_invariants(client, h_map)
    assert s1["Janitha"]["headline"] == "You are owed Rs. 3,000.00 overall"
    assert {p["label"] for p in s1["Janitha"]["pair_balances"]} == {
        "Lalitha owes you Rs. 1,000.00",
        "Thakshila owes you Rs. 1,000.00",
        "Melanka owes you Rs. 1,000.00",
    }
    assert s1["Lalitha"]["headline"] == "You owe Rs. 1,000.00 overall"
    assert s1["Lalitha"]["pair_balances"][0]["label"] == "You owe Janitha Rs. 1,000.00"
    assert s1["Janitha"]["activity"][0]["label"] == "you lent"
    assert s1["Lalitha"]["activity"][0]["label"] == "you borrowed"

    # 3. Lalitha collects 10,000 customer income -> Lalitha owes each other founder 2,500
    #    Combined with (2): Janitha<->Lalitha = +1,000 + +2,500 = +3,500 (Lalitha owes Janitha Rs. 3,500)
    #    Thakshila<->Lalitha = +2,500 (Lalitha owes Thakshila), Thakshila<->Janitha = -1,000 (Thakshila owes Janitha)
    async with factory() as db:
        oid = str(uuid.uuid4())
        db.add(Order(
            id=oid, order_number="ORD-PAIR-1", customer_name="C", order_type="3D_PRINTING",
            status="QUEUED", payment_status="UNPAID", paid_amount_lkr=Decimal("0.00"),
            total_amount_lkr=Decimal("10000.00"), estimated_amount_lkr=Decimal("10000.00"),
            assigned_partner="Lalitha", created_at=datetime.now(timezone.utc),
        ))
        await db.commit()
    r_pay = await client.post(
        f"/api/v1/commercial/orders/{oid}/record-payment",
        headers=h_map["Lalitha"],
        json={"amount": "10000.00", "collected_by_founder_id": founders["Lalitha"], "payment_method": "Cash"},
    )
    assert r_pay.status_code == 200

    s2 = await _assert_pair_invariants(client, h_map)
    j_pairs = {p["display_name"]: p["label"] for p in s2["Janitha"]["pair_balances"]}
    assert j_pairs["Lalitha"] == "Lalitha owes you Rs. 3,500.00"
    assert j_pairs["Thakshila"] == "Thakshila owes you Rs. 1,000.00"
    assert s2["Lalitha"]["headline"] == "You owe Rs. 8,500.00 overall"
    # Latest activity is INCOME: collector borrowed, others lent
    assert s2["Lalitha"]["activity"][0]["kind"] == "INCOME"
    assert s2["Lalitha"]["activity"][0]["label"] == "you borrowed"
    assert s2["Thakshila"]["activity"][0]["label"] == "you lent"

    # 4. Pending settlement does NOT change pair balances; confirmed settlement adjusts ONLY those two
    r_set = await client.post(
        "/api/v1/founders/settlements",
        headers=h_map["Lalitha"],
        json={
            "from_founder_id": founders["Lalitha"],
            "to_founder_id": founders["Janitha"],
            "amount_lkr": "3500.00",
            "description": "Settle with Janitha",
        },
    )
    assert r_set.status_code == 201
    set_id = r_set.json()["id"]
    # Still unchanged while PENDING
    s_pending = await _assert_pair_invariants(client, h_map)
    assert {p["display_name"]: p["label"] for p in s_pending["Janitha"]["pair_balances"]}["Lalitha"] == "Lalitha owes you Rs. 3,500.00"

    assert (await client.post(f"/api/v1/founders/settlements/{set_id}/confirm", headers=h_map["Janitha"])).status_code == 200
    s3 = await _assert_pair_invariants(client, h_map)
    # Lalitha is now settled with Janitha (omitted from non-zero list!)
    assert "Lalitha" not in {p["display_name"] for p in s3["Janitha"]["pair_balances"]}
    # Thakshila & Melanka see "not involved" on the settlement activity item; sender/receiver see paid/received
    assert s3["Thakshila"]["activity"][0]["kind"] == "TRANSFER"
    assert s3["Thakshila"]["activity"][0]["label"] == "not involved"
    assert s3["Thakshila"]["activity"][0]["description"] == "Lalitha paid Janitha"
    assert s3["Lalitha"]["activity"][0]["label"] == "you paid"
    assert s3["Lalitha"]["activity"][0]["description"] == "You paid Janitha"
    assert s3["Janitha"]["activity"][0]["label"] == "you received"
    assert s3["Janitha"]["activity"][0]["description"] == "Lalitha paid you"

    # 5. Voiding the original 4,000 expense reverses pair balances accurately
    r_void = await client.post(
        f"/api/v1/founders/expenses/{exp_id}/void",
        headers=h_map["Melanka"],
        json={"reason": "Wrong receipt"},
    )
    assert r_void.status_code == 200
    s4 = await _assert_pair_invariants(client, h_map)
    assert s4["Janitha"]["activity"][0]["is_reversal"] is True
    j_pairs_after = {p["display_name"]: Decimal(p["amount_lkr"]) for p in s4["Janitha"]["pair_balances"]}
    assert j_pairs_after["Lalitha"] == Decimal("-1000.00")
    assert "Thakshila" not in j_pairs_after
    assert "Melanka" not in j_pairs_after


@pytest.mark.asyncio
async def test_personal_summary_random_sequence_including_subset_splits(pg_summary_env):
    client, factory = pg_summary_env
    h_map = {
        "Janitha": await _login(client, "janitha@visioncraft.lk"),
        "Lalitha": await _login(client, "lalitha@visioncraft.lk"),
        "Thakshila": await _login(client, "thakshila@visioncraft.lk"),
        "Melanka": await _login(client, "melanka@visioncraft.lk"),
    }
    founders, accounts = await _load_ids(factory)
    names = list(founders.keys())
    rng = random.Random(2026)
    voidable: list[str] = []

    for i in range(16):
        choices = ["subset_exp", "payment", "settlement"]
        if voidable:
            choices.append("void")
        act = rng.choice(choices)
        amt = f"{rng.randint(101, 25000) / 100:.2f}"
        if act == "subset_exp":
            payer = rng.choice(names)
            part_names = rng.sample(names, rng.randint(1, 4))
            r = await client.post(
                "/api/v1/founders/expenses",
                headers=h_map[payer],
                json={
                    "vendor": f"V{i}",
                    "category_account_id": accounts["5010"],
                    "amount": amt,
                    "description": f"Subset {i}",
                    "split_method": "EQUAL",
                    "split_inputs": {"members": [founders[n] for n in part_names]},
                },
            )
            assert r.status_code == 201, r.text
            voidable.append(r.json()["id"])
        elif act == "payment":
            collector = rng.choice(names)
            async with factory() as db:
                oid = str(uuid.uuid4())
                db.add(Order(
                    id=oid, order_number=f"ORD-PR-{i}", customer_name="C", order_type="PCB_PRINTING",
                    status="QUEUED", payment_status="UNPAID", paid_amount_lkr=Decimal("0.00"),
                    total_amount_lkr=Decimal(amt), estimated_amount_lkr=Decimal(amt),
                    assigned_partner=collector, created_at=datetime.now(timezone.utc),
                ))
                await db.commit()
            assert (
                await client.post(
                    f"/api/v1/commercial/orders/{oid}/record-payment",
                    headers=h_map[collector],
                    json={"amount": amt, "collected_by_founder_id": founders[collector], "payment_method": "Cash"},
                )
            ).status_code == 200
        elif act == "settlement":
            sender, recip = rng.sample(names, 2)
            s = await client.post(
                "/api/v1/founders/settlements",
                headers=h_map[sender],
                json={"from_founder_id": founders[sender], "to_founder_id": founders[recip], "amount_lkr": amt, "description": f"S{i}"},
            )
            assert s.status_code == 201
            assert (await client.post(f"/api/v1/founders/settlements/{s.json()['id']}/confirm", headers=h_map[recip])).status_code == 200
        else:
            eid = voidable.pop(0)
            voider = rng.choice(names)
            assert (
                await client.post(f"/api/v1/founders/expenses/{eid}/void", headers=h_map[voider], json={"reason": f"Void {i}"})
            ).status_code == 200

    await _assert_pair_invariants(client, h_map)


@pytest.mark.asyncio
async def test_settlement_activity_sender_receiver_uninvolved_and_reversed(pg_summary_env):
    from app.modules.founders.models import SharedEvent
    from app.modules.founders.posting_service import reverse_shared_event

    client, factory = pg_summary_env
    h_map = {
        "Janitha": await _login(client, "janitha@visioncraft.lk"),
        "Lalitha": await _login(client, "lalitha@visioncraft.lk"),
        "Thakshila": await _login(client, "thakshila@visioncraft.lk"),
        "Melanka": await _login(client, "melanka@visioncraft.lk"),
    }
    founders, _ = await _load_ids(factory)

    r_set = await client.post(
        "/api/v1/founders/settlements",
        headers=h_map["Janitha"],
        json={
            "from_founder_id": founders["Janitha"],
            "to_founder_id": founders["Lalitha"],
            "amount_lkr": "1250.00",
            "description": "filament",
        },
    )
    assert r_set.status_code == 201
    set_id = r_set.json()["id"]
    assert (
        await client.post(f"/api/v1/founders/settlements/{set_id}/confirm", headers=h_map["Lalitha"])
    ).status_code == 200

    # Sender (Janitha)
    s_sender = (await client.get("/api/v1/founders/my-summary", headers=h_map["Janitha"])).json()
    item_s = s_sender["activity"][0]
    assert item_s["kind"] == "TRANSFER"
    assert item_s["is_reversal"] is False
    assert item_s["title"] == "Settlement · filament"
    assert item_s["description"] == "You paid Lalitha"
    assert item_s["involvement"] == "paid"
    assert item_s["label"] == "you paid"
    assert Decimal(item_s["my_amount_lkr"]) == Decimal("1250.00")

    # Receiver (Lalitha)
    s_recv = (await client.get("/api/v1/founders/my-summary", headers=h_map["Lalitha"])).json()
    item_r = s_recv["activity"][0]
    assert item_r["kind"] == "TRANSFER"
    assert item_r["is_reversal"] is False
    assert item_r["title"] == "Settlement · filament"
    assert item_r["description"] == "Janitha paid you"
    assert item_r["involvement"] == "received"
    assert item_r["label"] == "you received"
    assert Decimal(item_r["my_amount_lkr"]) == Decimal("1250.00")

    # Uninvolved (Thakshila)
    s_other = (await client.get("/api/v1/founders/my-summary", headers=h_map["Thakshila"])).json()
    item_o = s_other["activity"][0]
    assert item_o["kind"] == "TRANSFER"
    assert item_o["is_reversal"] is False
    assert item_o["title"] == "Settlement · filament"
    assert item_o["description"] == "Janitha paid Lalitha"
    assert item_o["involvement"] == "not_involved"
    assert item_o["label"] == "not involved"
    assert Decimal(item_o["my_amount_lkr"]) == Decimal("0.00")

    # Reverse the settlement event and verify reversed rows are clearly marked
    async with factory() as db:
        orig_ev = (
            await db.execute(
                select(SharedEvent).where(
                    SharedEvent.source_type == "SETTLEMENT",
                    SharedEvent.source_id == set_id,
                    SharedEvent.reversal_of_id.is_(None),
                )
            )
        ).scalar_one()
        await reverse_shared_event(db, original_event_id=orig_ev.id, reason="Sent in error")
        await db.commit()

    rev_sender = (await client.get("/api/v1/founders/my-summary", headers=h_map["Janitha"])).json()["activity"][0]
    assert rev_sender["is_reversal"] is True
    assert rev_sender["title"] == "Voided Settlement · filament"
    assert rev_sender["description"] == "Reversed: You paid Lalitha"
    assert rev_sender["label"] == "you paid"

    rev_recv = (await client.get("/api/v1/founders/my-summary", headers=h_map["Lalitha"])).json()["activity"][0]
    assert rev_recv["is_reversal"] is True
    assert rev_recv["title"] == "Voided Settlement · filament"
    assert rev_recv["description"] == "Reversed: Janitha paid you"
    assert rev_recv["label"] == "you received"

    rev_other = (await client.get("/api/v1/founders/my-summary", headers=h_map["Thakshila"])).json()["activity"][0]
    assert rev_other["is_reversal"] is True
    assert rev_other["title"] == "Voided Settlement · filament"
    assert rev_other["description"] == "Reversed: Janitha paid Lalitha"
    assert rev_other["label"] == "not involved"
