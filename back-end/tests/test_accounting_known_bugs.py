"""Characterization tests for known accounting bugs (Phase 0).

Each test asserts the CORRECT target behaviour from SPLITWISE_IMPLEMENTATION_PLAN.md
and is marked ``xfail(strict=True)`` until the corresponding phase fixes it.
If a test unexpectedly passes, pytest fails so we know to remove the marker.
"""
from datetime import date
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounting.ledger_service import LedgerService
from app.modules.accounting.models import Account


async def _login(client: AsyncClient, email: str, password: str = "Password123!") -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _register_customer(client: AsyncClient, email: str) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "CustomerPassword123!", "full_name": "Customer User"},
    )
    assert reg.status_code in (200, 201), reg.text
    return await _login(client, email, "CustomerPassword123!")


async def _accounts_by_code(client: AsyncClient, headers: dict[str, str]) -> dict[str, str]:
    res = await client.get("/api/v1/accounting/accounts", headers=headers)
    assert res.status_code == 200, res.text
    return {a["code"]: a["id"] for a in res.json()}


async def _founders_by_name(client: AsyncClient, headers: dict[str, str]) -> dict[str, dict]:
    res = await client.get("/api/v1/founders", headers=headers)
    assert res.status_code == 200, res.text
    return {f["display_name"]: f for f in res.json()}


async def _positions_by_name(client: AsyncClient, headers: dict[str, str]) -> dict[str, dict]:
    res = await client.get("/api/v1/founders/settlements", headers=headers)
    assert res.status_code == 200, res.text
    return {p["display_name"]: p for p in res.json()["positions"]}


async def _create_pcb_order(client: AsyncClient, headers: dict[str, str], area_cm2: float = 100.0) -> dict:
    # At default 15 LKR/cm², 100 cm² => LKR 1,500; 266.67 cm² => ~4,000.05; 66.67 => ~1,000.05
    res = await client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "BugCheckBoard",
            "customer_name": "Test Client",
            "customer_phone": "0771234567",
            "customer_email": "client@example.com",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": area_cm2,
            "quantity": 1,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_c1_reimbursement_from_collector_cash_zeroes_all_balances(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    h_b = await _login(async_client, "lalitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)
    founders = await _founders_by_name(async_client, h_a)

    # A submits 4,000 expense (posts immediately to shared events)
    claim = (await async_client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "Shop", "category_account_id": accs["5010"], "amount": 4000, "description": "Filament"},
    )).json()
    assert claim["status"] == "POSTED"

    # Create order of 4,000.00 and have B collect 4,000.00
    order = await _create_pcb_order(async_client, h_b, area_cm2=266.67)
    await async_client.patch(f"/api/v1/commercial/orders/{order['id']}/revise-price", headers=h_b,
                             json={"revised_amount_lkr": 4000.00, "revision_notes": "Exact 4000"})
    await async_client.post(f"/api/v1/commercial/orders/{order['id']}/customer-confirm-revision", headers=h_b, json={})
    await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_b,
        json={"amount": "4000.00", "payment_method": "Cash", "collected_by_founder_id": founders["Lalitha"]["id"]},
    )

    # Retired /reimburse returns 410 Gone; repayment is now a TRANSFER settlement from B to A confirmed by A
    reimb = await async_client.post(f"/api/v1/founders/expenses/{claim['id']}/reimburse", headers=h_b)
    assert reimb.status_code == 410

    settle = await async_client.post(
        "/api/v1/founders/settlements",
        headers=h_b,
        json={
            "from_founder_id": founders["Lalitha"]["id"],
            "to_founder_id": founders["Janitha"]["id"],
            "amount_lkr": "4000.00",
            "description": "Repay filament expense from collected cash",
        },
    )
    assert settle.status_code == 201
    conf = await async_client.post(f"/api/v1/founders/settlements/{settle.json()['id']}/confirm", headers=h_a)
    assert conf.status_code == 200

    pos = await _positions_by_name(async_client, h_a)
    for name in ("Janitha", "Lalitha", "Thakshila", "Melanka"):
        assert Decimal(str(pos[name]["net_balance_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_c2_direct_expense_updates_payer_balance(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)
    founders = await _founders_by_name(async_client, h_a)

    res = await async_client.post(
        "/api/v1/accounting/expenses/quick",
        headers=h_a,
        json={
            "expense_account_id": accs["6010"],
            "paid_by_founder_id": founders["Janitha"]["id"],
            "amount": "4000.00",
            "vendor": "CEB",
            "description": "Electricity",
        },
    )
    assert res.status_code == 201
    pos = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos["Janitha"]["net_balance_lkr"])) == Decimal("3000.00")


@pytest.mark.asyncio
async def test_c3_reset_unpaid_voids_receipts_and_reverts_invoice(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a, area_cm2=100.0)
    await async_client.post(f"/api/v1/commercial/orders/{order['id']}/generate-invoice", headers=h_a)
    await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_a,
        json={"payment_status": "PAID", "payment_method": "Cash", "collected_by_partner": "Janitha"},
    )
    await async_client.patch(
        f"/api/v1/commercial/orders/{order['id']}/payment",
        headers=h_a,
        json={"payment_status": "UNPAID"},
    )

    rep = (await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=h_a)).json()
    assert Decimal(str(rep["total_income_lkr"])) == Decimal("0.00")
    pos = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos["Janitha"]["customer_payments_received_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_c4_unknown_collector_rejected_422(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a)
    res = await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_a,
        json={"amount_paid_lkr": 100.00, "payment_method": "Cash", "collected_by_partner": "Nobody"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_c5_withdrawal_endpoint_retired_or_not_double_charging(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a, area_cm2=266.67)
    await async_client.patch(f"/api/v1/commercial/orders/{order['id']}/revise-price", headers=h_a,
                             json={"revised_amount_lkr": 4000.00, "revision_notes": "Exact"})
    await async_client.post(f"/api/v1/commercial/orders/{order['id']}/customer-confirm-revision", headers=h_a, json={})
    await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_a,
        json={"amount_paid_lkr": 4000.00, "payment_method": "Cash", "collected_by_partner": "Janitha"},
    )
    founders = await _founders_by_name(async_client, h_a)
    await async_client.post(
        "/api/v1/founders/withdrawals",
        headers=h_a,
        json={"founder_id": founders["Janitha"]["id"], "amount_lkr": 4000.00, "description": "Took cash"},
    )
    pos = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos["Janitha"]["net_balance_lkr"])) == Decimal("-3000.00")


@pytest.mark.asyncio
async def test_c6_drawings_debit_does_not_cancel_withdrawal_table(
    async_client: AsyncClient, db_session: AsyncSession
):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    founders = await _founders_by_name(async_client, h_a)
    accs = await _accounts_by_code(async_client, h_a)

    # Record withdrawal row + journal debit to Drawings (3021, classed EQUITY)
    await async_client.post(
        "/api/v1/founders/withdrawals",
        headers=h_a,
        json={"founder_id": founders["Janitha"]["id"], "amount_lkr": 1000.00, "description": "Drawing"},
    )
    await LedgerService.post_journal_entry(
        db=db_session,
        entry_number="JE-TEST-DRAW",
        description="Test drawing debit",
        lines_data=[
            {"account_id": accs["3021"], "debit": Decimal("1000.00"), "credit": Decimal("0.00")},
            {"account_id": accs["1010"], "debit": Decimal("0.00"), "credit": Decimal("1000.00")},
        ],
    )
    await db_session.commit()

    # Under shared events, neither the drawings equity account nor the withdrawal table affects founder balances
    pos = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos["Janitha"]["net_balance_lkr"])) == Decimal("0.00")
    assert Decimal(str(pos["Janitha"]["withdrawals_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_h1_submitted_expense_posts_immediately_to_balances_and_reports(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    h_b = await _login(async_client, "lalitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)

    res = await async_client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "Immediate", "category_account_id": accs["5010"], "amount": 4000, "description": "No approval"},
    )
    assert res.status_code == 201
    exp = res.json()
    assert exp["status"] == "POSTED"
    assert exp["added_by_name"]
    assert exp["voided_by_name"] is None

    pos = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos["Janitha"]["net_balance_lkr"])) == Decimal("3000.00")
    assert Decimal(str(pos["Lalitha"]["net_balance_lkr"])) == Decimal("-1000.00")
    rep = (await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=h_a)).json()
    assert Decimal(str(rep["total_expenses_lkr"])) == Decimal("4000.00")

    # Void requires a reason and restores balances & reports to 0 while recording who voided it
    assert (await async_client.post(
        f"/api/v1/founders/expenses/{exp['id']}/void", headers=h_b, json={"reason": "   "}
    )).status_code == 422

    void_res = await async_client.post(
        f"/api/v1/founders/expenses/{exp['id']}/void",
        headers=h_b,
        json={"reason": "Duplicate entry"},
    )
    assert void_res.status_code == 200
    voided = void_res.json()
    assert voided["status"] == "VOIDED"
    assert voided["added_by_name"] == exp["added_by_name"]
    assert voided["voided_by_name"]
    assert voided["voided_by_name"] != exp["added_by_name"]
    assert voided["void_reason"] == "Duplicate entry"

    pos_after = await _positions_by_name(async_client, h_a)
    assert Decimal(str(pos_after["Janitha"]["net_balance_lkr"])) == Decimal("0.00")
    rep_after = (await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=h_a)).json()
    assert Decimal(str(rep_after["total_expenses_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_h2_paid_with_smaller_amount_does_not_mark_order_paid(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a, area_cm2=100.0)  # total 1500
    res = await async_client.patch(
        f"/api/v1/commercial/orders/{order['id']}/payment",
        headers=h_a,
        json={"payment_status": "PAID", "paid_amount_lkr": 400.00, "collected_by_partner": "Janitha"},
    )
    data = res.json()
    assert res.status_code != 200 or data["payment_status"] != "PAID"


@pytest.mark.asyncio
async def test_h2_overpayment_rejected(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a, area_cm2=100.0)  # total 1500
    res = await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_a,
        json={"amount_paid_lkr": 1501.00, "collected_by_partner": "Janitha"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_payment_three_decimal_places_rejected(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    order = await _create_pcb_order(async_client, h_a, area_cm2=100.0)
    res = await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_a,
        json={"amount_paid_lkr": "10.005", "collected_by_partner": "Janitha"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_m1_balances_sum_to_zero_for_100_01(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)
    res = await async_client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "OddCents", "category_account_id": accs["5010"], "amount": "100.01", "description": "Rounding"},
    )
    assert res.status_code == 201
    pos = await _positions_by_name(async_client, h_a)
    total = sum(Decimal(str(p["net_balance_lkr"])) for p in pos.values())
    assert total == Decimal("0.00")


@pytest.mark.asyncio
async def test_m2_weekly_period_is_seven_days(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    rep = (await async_client.get("/api/v1/accounting/income-expenses?period=weekly", headers=h_a)).json()
    span_days = (date.fromisoformat(rep["end_date"]) - date.fromisoformat(rep["start_date"])).days
    assert span_days == 6


@pytest.mark.asyncio
async def test_m3_generic_reversal_of_claim_je_blocked(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)

    claim = (await async_client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "RevTest", "category_account_id": accs["5010"], "amount": 500, "description": "JE lock"},
    )).json()
    entries = (await async_client.get("/api/v1/accounting/journal", headers=h_a)).json()
    je = next(e for e in entries if e["source_document"] == claim["expense_number"])
    rev = await async_client.post(
        f"/api/v1/accounting/journal/{je['id']}/reverse",
        headers=h_a,
        json={"reason": "Should be blocked"},
    )
    assert rev.status_code == 409


@pytest.mark.asyncio
async def test_m4_direct_expense_to_inventory_asset_included_in_report(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)
    founders = await _founders_by_name(async_client, h_a)
    await async_client.post(
        "/api/v1/accounting/expenses/quick",
        headers=h_a,
        json={
            "expense_account_id": accs["1050"],
            "paid_by_founder_id": founders["Janitha"]["id"],
            "amount": "3000.00",
            "vendor": "Filament Co",
            "description": "PLA stock",
        },
    )
    rep = (await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=h_a)).json()
    assert Decimal(str(rep["total_expenses_lkr"])) == Decimal("3000.00")


@pytest.mark.asyncio
async def test_d2_expense_approval_endpoints_removed(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    accs = await _accounts_by_code(async_client, h_a)
    claim = (await async_client.post(
        "/api/v1/founders/expenses",
        headers=h_a,
        json={"vendor": "Self", "category_account_id": accs["5010"], "amount": 500, "description": "Own"},
    )).json()
    assert claim["status"] == "POSTED"
    assert (await async_client.post(f"/api/v1/founders/expenses/{claim['id']}/approve", headers=h_a)).status_code == 404
    assert (await async_client.post(f"/api/v1/founders/expenses/{claim['id']}/reject", headers=h_a)).status_code == 404


@pytest.mark.asyncio
async def test_d4_settlement_starts_pending_and_only_recipient_confirms(async_client: AsyncClient):
    h_a = await _login(async_client, "janitha@visioncraft.lk")
    founders = await _founders_by_name(async_client, h_a)
    s_res = await async_client.post(
        "/api/v1/founders/settlements",
        headers=h_a,
        json={
            "from_founder_id": founders["Janitha"]["id"],
            "to_founder_id": founders["Lalitha"]["id"],
            "amount_lkr": 1000.00,
            "description": "Unconfirmed transfer",
        },
    )
    assert s_res.status_code == 201
    settlement = s_res.json()
    assert settlement["status"] == "PENDING"
    conf = await async_client.post(f"/api/v1/founders/settlements/{settlement['id']}/confirm", headers=h_a)
    assert conf.status_code == 403


@pytest.mark.asyncio
async def test_rbac_customer_cannot_record_payment(async_client: AsyncClient):
    h_f = await _login(async_client, "janitha@visioncraft.lk")
    h_c = await _register_customer(async_client, "attacker@example.com")
    order = await _create_pcb_order(async_client, h_f)
    res = await async_client.post(
        f"/api/v1/commercial/orders/{order['id']}/record-payment",
        headers=h_c,
        json={"amount_paid_lkr": 100.00, "collected_by_partner": "Janitha"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_rbac_customer_cannot_list_founder_expenses(async_client: AsyncClient):
    h_c = await _register_customer(async_client, "snooper@example.com")
    res = await async_client.get("/api/v1/founders/expenses", headers=h_c)
    assert res.status_code == 403
