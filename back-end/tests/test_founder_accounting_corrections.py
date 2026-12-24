"""Tests covering the 12 Founder Accounting corrections and scenarios."""
import pytest
from decimal import Decimal
from datetime import date
from httpx import AsyncClient


async def get_founder_token(client: AsyncClient, email: str = "janitha@visioncraft.lk") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_1_founder_personally_pays_business_expense(async_client: AsyncClient):
    """Scenario 1: Founder personally pays a business expense."""
    token = await get_founder_token(async_client, "lalitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch COA
    coa_resp = await async_client.get("/api/v1/accounting/accounts", headers=headers)
    accounts = coa_resp.json()
    acc_map = {a["code"]: a["id"] for a in accounts}
    exp_acc_id = acc_map["5010"]  # Filaments expense

    # Lalitha pays LKR 8,000 for filaments -> posts immediately to shared events (no approval step)
    claim_resp = await async_client.post(
        "/api/v1/founders/expenses",
        headers=headers,
        json={
            "vendor": "Print Supplies Co",
            "category_account_id": exp_acc_id,
            "amount": 8000.00,
            "description": "Filament purchase paid personally",
        },
    )
    assert claim_resp.status_code == 201
    claim = claim_resp.json()
    assert claim["founder_name"] == "Lalitha"
    assert claim["status"] == "POSTED"
    assert claim["added_by_name"]
    assert Decimal(str(claim["amount"])) == Decimal("8000.00")

    # Founder overview immediately reflects the posted expense and balance
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    assert settle_resp.status_code == 200
    data = settle_resp.json()
    lalitha_pos = next(p for p in data["positions"] if p["display_name"] == "Lalitha")
    assert Decimal(str(lalitha_pos["personal_expenses_paid_lkr"])) == Decimal("8000.00")
    assert Decimal(str(lalitha_pos["net_balance_lkr"])) == Decimal("6000.00")
    assert Decimal(str(lalitha_pos["pending_claims_total_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_2_founder_contributes_money(async_client: AsyncClient):
    """Scenario 2: Founder contributes money."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch founders
    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    janitha_id = next(f["id"] for f in founders if f["display_name"] == "Janitha")

    # Janitha contributes LKR 50,000
    contrib_resp = await async_client.post(
        "/api/v1/founders/contributions",
        headers=headers,
        json={
            "founder_id": janitha_id,
            "amount_lkr": 50000.00,
            "description": "Equipment fund contribution",
        },
    )
    assert contrib_resp.status_code == 201

    # Under shared events (C5/D3), legacy contribution rows are NOT balance events
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    data = settle_resp.json()
    janitha_pos = next(p for p in data["positions"] if p["display_name"] == "Janitha")
    assert Decimal(str(janitha_pos["net_balance_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_3_founder_withdraws_money(async_client: AsyncClient):
    """Scenario 3: Founder withdraws money."""
    token = await get_founder_token(async_client, "melanka@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    melanka_id = next(f["id"] for f in founders if f["display_name"] == "Melanka")

    # Melanka withdraws LKR 10,000
    w_resp = await async_client.post(
        "/api/v1/founders/withdrawals",
        headers=headers,
        json={
            "founder_id": melanka_id,
            "amount_lkr": 10000.00,
            "description": "Personal drawing",
        },
    )
    assert w_resp.status_code == 201

    # Under shared events (C5/D3), legacy withdrawal rows are NOT balance events
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    data = settle_resp.json()
    melanka_pos = next(p for p in data["positions"] if p["display_name"] == "Melanka")
    assert Decimal(str(melanka_pos["net_balance_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_4_one_founder_reimburses_or_settles_with_another(async_client: AsyncClient):
    """Scenario 4: One founder reimburses or settles with another founder."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    janitha_id = next(f["id"] for f in founders if f["display_name"] == "Janitha")
    lalitha_id = next(f["id"] for f in founders if f["display_name"] == "Lalitha")

    # Janitha proposes LKR 5,000 settlement to Lalitha (PENDING until recipient confirms - D4)
    s_resp = await async_client.post(
        "/api/v1/founders/settlements",
        headers=headers,
        json={
            "from_founder_id": janitha_id,
            "to_founder_id": lalitha_id,
            "amount_lkr": 5000.00,
            "description": "Settlement for shared tools",
        },
    )
    assert s_resp.status_code == 201
    settlement = s_resp.json()
    assert settlement["status"] == "PENDING"
    assert Decimal(str(settlement["amount_lkr"])) == Decimal("5000.00")
    assert settlement["from_founder_name"] == "Janitha"
    assert settlement["to_founder_name"] == "Lalitha"

    # Recipient (Lalitha) confirms
    lalitha_token = await get_founder_token(async_client, "lalitha@visioncraft.lk")
    conf_resp = await async_client.post(
        f"/api/v1/founders/settlements/{settlement['id']}/confirm",
        headers={"Authorization": f"Bearer {lalitha_token}"},
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["status"] == "CONFIRMED"


@pytest.mark.asyncio
async def test_5_customer_payment_collected_by_specific_founder(async_client: AsyncClient):
    """Scenario 5: Customer payment collected by a specific founder."""
    token = await get_founder_token(async_client, "thakshila@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Create a PCB order
    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "SensorBoard",
            "customer_name": "Nalaka Silva",
            "customer_phone": "0771234567",
            "customer_email": "nalaka@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 2,
            "notes": "CNC single sided",
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    order_id = order["id"]

    # Generate invoice for order
    inv_resp = await async_client.post(f"/api/v1/commercial/orders/{order_id}/generate-invoice", headers=headers)
    assert inv_resp.status_code in [200, 201]
    inv = inv_resp.json()
    total_due = Decimal(str(inv["total_amount_lkr"]))

    # Thakshila collects full payment
    pay_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": float(total_due),
            "payment_method": "Cash",
            "collected_by_partner": "Thakshila",
            "notes": "Collected at studio counter",
        },
    )
    assert pay_resp.status_code == 200
    paid_order = pay_resp.json()
    assert paid_order["payment_status"] == "PAID"
    assert paid_order["payment_collected_by"] == "Thakshila"

    # Verify Thakshila's founder overview reflects cash held
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    data = settle_resp.json()
    thakshila_pos = next(p for p in data["positions"] if p["display_name"] == "Thakshila")
    assert Decimal(str(thakshila_pos["customer_payments_received_lkr"])) == total_due


@pytest.mark.asyncio
async def test_6_and_7_partial_customer_payment_then_remaining_balance(async_client: AsyncClient):
    """Scenarios 6 & 7: Partial customer payment leaves balance, then remaining balance is paid."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Create order
    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "MotorDriver",
            "customer_name": "Saman Kumara",
            "customer_phone": "0719876543",
            "customer_email": "saman@example.com",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": 100.0,
            "quantity": 1,
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    order_id = order["id"]

    # Generate invoice
    inv_resp = await async_client.post(f"/api/v1/commercial/orders/{order_id}/generate-invoice", headers=headers)
    assert inv_resp.status_code in [200, 201]
    total_amount = Decimal(str(inv_resp.json()["total_amount_lkr"]))
    partial_amount = Decimal("500.00")
    remaining_amount = total_amount - partial_amount

    # Scenario 6: Partial payment
    pay1_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": float(partial_amount),
            "payment_method": "Bank Transfer",
            "collected_by_partner": "Janitha",
        },
    )
    assert pay1_resp.status_code == 200
    p1 = pay1_resp.json()
    assert p1["payment_status"] == "PARTIALLY_PAID"
    assert Decimal(str(p1["paid_amount_lkr"])) == partial_amount

    # Scenario 7: Pay remaining balance
    pay2_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": float(remaining_amount),
            "payment_method": "Cash",
            "collected_by_partner": "Janitha",
        },
    )
    assert pay2_resp.status_code == 200
    p2 = pay2_resp.json()
    assert p2["payment_status"] == "PAID"
    assert Decimal(str(p2["paid_amount_lkr"])) == total_amount


@pytest.mark.asyncio
async def test_8_duplicate_payment_recording_prevented(async_client: AsyncClient):
    """Scenario 8: Duplicate payment recording prevented."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "PowerBoard",
            "customer_name": "Test Customer",
            "customer_phone": "0770000000",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_resp.json()["id"]
    await async_client.post(f"/api/v1/commercial/orders/{order_id}/generate-invoice", headers=headers)

    # Full payment
    full_amt = float(order_resp.json()["total_amount_lkr"])
    await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": full_amt,
            "payment_method": "Cash",
            "collected_by_partner": "Janitha",
        },
    )

    # Attempting duplicate payment must fail with 400
    dup_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": full_amt,
            "payment_method": "Cash",
            "collected_by_partner": "Janitha",
        },
    )
    assert dup_resp.status_code == 400
    assert "already fully paid" in dup_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_9_balances_recalculate_accurately_after_transactions(async_client: AsyncClient):
    """Scenario 9: Balances recalculate accurately across all four founders."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    janitha_id = next(f["id"] for f in founders if f["display_name"] == "Janitha")
    melanka_id = next(f["id"] for f in founders if f["display_name"] == "Melanka")

    coa_resp = await async_client.get("/api/v1/accounting/accounts", headers=headers)
    acc_map = {a["code"]: a["id"] for a in coa_resp.json()}

    # Janitha pays 20,000 direct business expense
    r1 = await async_client.post(
        "/api/v1/accounting/expenses/quick",
        headers=headers,
        json={
            "expense_account_id": acc_map["5010"],
            "paid_by_founder_id": janitha_id,
            "amount": "20000.00",
            "vendor": "Vendor A",
            "description": "Shared stock A",
        },
    )
    assert r1.status_code == 201

    # Melanka pays 40,000 direct business expense
    r2 = await async_client.post(
        "/api/v1/accounting/expenses/quick",
        headers=headers,
        json={
            "expense_account_id": acc_map["5010"],
            "paid_by_founder_id": melanka_id,
            "amount": "40000.00",
            "vendor": "Vendor B",
            "description": "Shared stock B",
        },
    )
    assert r2.status_code == 201

    # Total expenses = 60,000. Equal share per founder = 15,000.
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    data = settle_resp.json()
    positions = {p["display_name"]: p for p in data["positions"]}

    assert Decimal(str(positions["Janitha"]["expense_share_lkr"])) == Decimal("15000.00")
    assert Decimal(str(positions["Melanka"]["expense_share_lkr"])) == Decimal("15000.00")
    # Janitha paid 20k, share 15k -> Net balance +5,000 (TO_RECEIVE)
    assert Decimal(str(positions["Janitha"]["net_balance_lkr"])) == Decimal("5000.00")
    assert positions["Janitha"]["status"] == "TO_RECEIVE"
    # Melanka paid 40k, share 15k -> Net balance +25,000 (TO_RECEIVE)
    assert Decimal(str(positions["Melanka"]["net_balance_lkr"])) == Decimal("25000.00")
    assert sum(Decimal(str(p["net_balance_lkr"])) for p in data["positions"]) == Decimal("0.00")


@pytest.mark.asyncio
async def test_10_income_and_expense_periodic_summary_calculation(async_client: AsyncClient):
    """Scenario 10: Periodic income & expense summary (Daily, Weekly, Monthly, Custom)."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Test daily period
    d_resp = await async_client.get("/api/v1/accounting/income-expenses?period=daily", headers=headers)
    assert d_resp.status_code == 200
    assert d_resp.json()["period"] == "daily"

    # Test weekly period
    w_resp = await async_client.get("/api/v1/accounting/income-expenses?period=weekly", headers=headers)
    assert w_resp.status_code == 200
    assert w_resp.json()["period"] == "weekly"

    # Test monthly period
    m_resp = await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=headers)
    assert m_resp.status_code == 200
    assert m_resp.json()["period"] == "monthly"

    # Test custom period
    c_resp = await async_client.get(
        "/api/v1/accounting/income-expenses?period=custom&start_date=2026-01-01&end_date=2026-12-31",
        headers=headers,
    )
    assert c_resp.status_code == 200
    assert c_resp.json()["period"] == "custom"


@pytest.mark.asyncio
async def test_11_settlements_are_transfers_not_income_or_expenses(async_client: AsyncClient):
    """Scenario 11: Founder settlements do not inflate business income or expenses."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # Check initial income/expense
    initial_resp = await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=headers)
    initial_income = Decimal(str(initial_resp.json()["total_income_lkr"]))
    initial_expense = Decimal(str(initial_resp.json()["total_expenses_lkr"]))

    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    janitha_id = next(f["id"] for f in founders if f["display_name"] == "Janitha")
    lalitha_id = next(f["id"] for f in founders if f["display_name"] == "Lalitha")

    # Record inter-founder settlement of 15,000
    await async_client.post(
        "/api/v1/founders/settlements",
        headers=headers,
        json={
            "from_founder_id": janitha_id,
            "to_founder_id": lalitha_id,
            "amount_lkr": 15000.00,
            "description": "Founder-to-founder rebalancing",
            "confirmed": True,
        },
    )

    # Verify income/expense is identical
    after_resp = await async_client.get("/api/v1/accounting/income-expenses?period=monthly", headers=headers)
    assert Decimal(str(after_resp.json()["total_income_lkr"])) == initial_income
    assert Decimal(str(after_resp.json()["total_expenses_lkr"])) == initial_expense


@pytest.mark.asyncio
async def test_12_founder_a_owes_founder_b_settlement_updates_net_balance(async_client: AsyncClient):
    """Scenario 12: Founder A owes Founder B, settlement recorded, net balance updates."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    f_resp = await async_client.get("/api/v1/founders", headers=headers)
    founders = f_resp.json()
    janitha_id = next(f["id"] for f in founders if f["display_name"] == "Janitha")
    melanka_id = next(f["id"] for f in founders if f["display_name"] == "Melanka")

    # Janitha proposes settlement paying Melanka 3,000 (PENDING until recipient confirms - D4)
    s_resp = await async_client.post(
        "/api/v1/founders/settlements",
        headers=headers,
        json={
            "from_founder_id": janitha_id,
            "to_founder_id": melanka_id,
            "amount_lkr": 3000.00,
            "description": "Debt settlement",
        },
    )
    assert s_resp.status_code == 201
    settlement_id = s_resp.json()["id"]

    # Melanka (recipient) confirms
    melanka_token = await get_founder_token(async_client, "melanka@visioncraft.lk")
    conf_resp = await async_client.post(
        f"/api/v1/founders/settlements/{settlement_id}/confirm",
        headers={"Authorization": f"Bearer {melanka_token}"},
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["status"] == "CONFIRMED"

    # Check overview
    settle_resp = await async_client.get("/api/v1/founders/settlements", headers=headers)
    data = settle_resp.json()
    positions = {p["display_name"]: p for p in data["positions"]}

    assert Decimal(str(positions["Janitha"]["settlements_paid_lkr"])) == Decimal("3000.00")
    assert Decimal(str(positions["Melanka"]["settlements_received_lkr"])) == Decimal("3000.00")

