"""Tests for quote-only PCB pricing flow.

Verifies:
1. Guests & customers receive NO price, rate, cost, or formula fields from PCB analysis APIs.
2. GET /api/v1/pcb/settings/milling-rate is restricted to founders/staff (401/403 for guests/customers).
3. PCB quote & order requests from guests/customers contain NO price fields before a founder quotes them.
4. Founders DO see board details, milling rate, and internal suggested_price_lkr.
5. Unpriced PCB requests cannot be invoiced, paid, or show as PAID.
6. After a founder sets the final price, the customer sees only that final price (internal rates/discounts hidden).
"""
from decimal import Decimal
import pytest
from httpx import AsyncClient

FORBIDDEN_BEFORE_QUOTE_KEYS = {
    "rate_per_cm2_lkr",
    "milling_rate_per_cm2_lkr",
    "calculated_price_lkr",
    "suggested_price_lkr",
    "suggested_unit_price_lkr",
    "estimated_price_lkr",
    "estimated_milling_cost_lkr",
    "formula_applied",
    "subtotal_lkr",
    "discount_lkr",
    "total_amount_lkr",
    "estimated_amount_lkr",
    "final_amount_lkr",
    "unit_price_lkr",
    "total_price_lkr",
    "paid_amount_lkr",
}

FORBIDDEN_INTERNAL_KEYS_ALWAYS = {
    "rate_per_cm2_lkr",
    "milling_rate_per_cm2_lkr",
    "suggested_price_lkr",
    "suggested_unit_price_lkr",
    "estimated_price_lkr",
    "estimated_milling_cost_lkr",
    "formula_applied",
    "discount_lkr",
    "subtotal_lkr",
    "unit_price_lkr",
    "total_price_lkr",
    "estimated_amount_lkr",
}


def _collect_keys(obj) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys.update(_collect_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_keys(item))
    return keys


async def _login_founder(client: AsyncClient) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": "janitha@visioncraft.lk", "password": "Password123!"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _register_and_login_customer(client: AsyncClient, email: str) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "CustomerPassword123!", "full_name": "PCB Customer"},
    )
    assert reg.status_code in (200, 201), reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CustomerPassword123!"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_pcb_analysis_and_rate_settings_hidden_from_public_and_customers(async_client: AsyncClient):
    # 1. Guest cannot read internal milling rate
    assert (await async_client.get("/api/v1/pcb/settings/milling-rate")).status_code in (401, 403)

    # 2. Guest sample-board response contains geometry only (no price/rate/formula)
    guest_res = await async_client.post("/api/v1/pcb/sample-board?pcb_thickness_mm=1.6")
    assert guest_res.status_code == 200, guest_res.text
    guest_data = guest_res.json()
    assert guest_data["area_cm2"] > 0
    assert _collect_keys(guest_data).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # 3. Customer cannot read milling rate and sees no price on sample-board
    cust_headers = await _register_and_login_customer(async_client, "pcb-nopr@example.com")
    assert (
        await async_client.get("/api/v1/pcb/settings/milling-rate", headers=cust_headers)
    ).status_code == 403
    cust_res = await async_client.post(
        "/api/v1/pcb/sample-board?pcb_thickness_mm=1.6",
        headers=cust_headers,
    )
    assert cust_res.status_code == 200, cust_res.text
    assert _collect_keys(cust_res.json()).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # 4. Founder DOES see milling rate and suggested_price_lkr
    founder_headers = await _login_founder(async_client)
    assert (
        await async_client.get("/api/v1/pcb/settings/milling-rate", headers=founder_headers)
    ).status_code == 200
    f_res = await async_client.post(
        "/api/v1/pcb/sample-board?pcb_thickness_mm=1.6",
        headers=founder_headers,
    )
    assert f_res.status_code == 200, f_res.text
    f_data = f_res.json()
    assert Decimal(str(f_data["suggested_price_lkr"])) > 0
    assert Decimal(str(f_data["rate_per_cm2_lkr"])) > 0


@pytest.mark.asyncio
async def test_pcb_quote_request_hides_prices_until_quoted_and_blocks_unpriced_payment(async_client: AsyncClient):
    cust_email = "pcb-quote-flow@example.com"
    cust_headers = await _register_and_login_customer(async_client, cust_email)
    founder_headers = await _login_founder(async_client)

    # Customer submits PCB quote request
    q_res = await async_client.post(
        "/api/v1/pcb/quotation",
        headers=cust_headers,
        json={
            "board_name": "SensorBoard",
            "customer_name": "PCB Customer",
            "customer_email": cust_email,
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "layer_count": 1,
            "quantity": 2,
        },
    )
    assert q_res.status_code == 201, q_res.text
    q_cust = q_res.json()
    quote_id = q_cust["id"]
    assert q_cust["status"] == "PENDING_REVIEW"
    assert _collect_keys(q_cust).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # Founder sees board specs and internal suggested_price_lkr
    f_q = (await async_client.get(f"/api/v1/commercial/quotations/{quote_id}", headers=founder_headers)).json()
    assert f_q["technical_details"]["board_name"] == "SensorBoard"
    assert Decimal(str(f_q["technical_details"]["suggested_price_lkr"])) >= Decimal("1000.00")

    # Unquoted PCB request cannot generate an invoice
    assert (
        await async_client.post(f"/api/v1/commercial/quotations/{quote_id}/generate-invoice", headers=founder_headers)
    ).status_code == 400

    # Founder sets final price
    assert (
        await async_client.patch(
            f"/api/v1/commercial/quotations/{quote_id}/revise-price",
            headers=founder_headers,
            json={"revised_amount_lkr": "1200.00", "revision_notes": "Final CNC quote"},
        )
    ).status_code == 200

    # Customer now sees only the final price; internal rates/suggested/discounts remain hidden
    after_q = (await async_client.get(f"/api/v1/commercial/quotations/{quote_id}", headers=cust_headers)).json()
    assert Decimal(str(after_q["final_amount_lkr"])) == Decimal("1200.00")
    assert Decimal(str(after_q["total_amount_lkr"])) == Decimal("1200.00")
    assert _collect_keys(after_q).isdisjoint(FORBIDDEN_INTERNAL_KEYS_ALWAYS)

    # Unpriced PCB order cannot accept payment or show as PAID
    ord_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=cust_headers,
        json={
            "board_name": "OrderBoard",
            "customer_name": "PCB Customer",
            "customer_email": cust_email,
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "layer_count": 1,
            "quantity": 1,
        },
    )
    assert ord_res.status_code == 201, ord_res.text
    ord_cust = ord_res.json()
    assert ord_cust["payment_status"] == "UNPAID"
    assert _collect_keys(ord_cust).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    founders = (await async_client.get("/api/v1/founders", headers=founder_headers)).json()
    assert (
        await async_client.post(
            f"/api/v1/commercial/orders/{ord_cust['id']}/record-payment",
            headers=founder_headers,
            json={"amount": "100.00", "collected_by_founder_id": founders[0]["id"], "payment_method": "Cash"},
        )
    ).status_code == 400
