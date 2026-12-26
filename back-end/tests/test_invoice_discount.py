"""Tests for invoice discount eligibility (orders strictly above Rs. 10,000.00)."""
from decimal import Decimal
import uuid
import pytest
from httpx import AsyncClient


async def _login_founder(client: AsyncClient) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": "janitha@visioncraft.lk", "password": "Password123!"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _create_order_with_price(client: AsyncClient, headers: dict[str, str], amount: str) -> str:
    payload = {
        "customer_name": f"Discount Test {uuid.uuid4().hex[:6]}",
        "customer_phone": "+94771234567",
        "customer_email": f"disc-{uuid.uuid4().hex[:6]}@example.com",
        "order_type": "3D_PRINTING",
        "items": [
            {
                "title": "Custom Enclosure",
                "material": "PLA+",
                "layer_height_mm": 0.2,
                "filament_grams": 100.0,
                "estimated_hours": 3.0,
                "quantity": 1,
                "unit_price_lkr": float(amount),
            }
        ],
    }
    res = await client.post("/api/v1/commercial/orders", json=payload, headers=headers)
    assert res.status_code in (200, 201), res.text
    order_id = res.json()["id"]

    # Set final price explicitly as founder
    rev = await client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        json={"final_amount_lkr": float(amount), "price_revision_notes": "Confirmed test price"},
        headers=headers,
    )
    assert rev.status_code == 200, rev.text
    return order_id


@pytest.mark.asyncio
async def test_order_above_10000_accepts_discount(async_client: AsyncClient):
    headers = await _login_founder(async_client)
    order_id = await _create_order_with_price(async_client, headers, "12000.00")

    res = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        json={"due_days": 14, "discount_lkr": 1500.00, "notes": "Bulk order"},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    inv = res.json()
    assert Decimal(str(inv["subtotal_lkr"])) == Decimal("12000.00")
    assert Decimal(str(inv["discount_lkr"])) == Decimal("1500.00")
    assert Decimal(str(inv["total_amount_lkr"])) == Decimal("10500.00")

    # Verify linked order total reflects discounted grand total for accurate payment balance
    ord_res = await async_client.get(f"/api/v1/commercial/orders/{order_id}", headers=headers)
    assert ord_res.status_code == 200, ord_res.text
    assert Decimal(str(ord_res.json()["total_amount_lkr"])) == Decimal("10500.00")


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", ["7500.00", "10000.00"])
async def test_order_at_or_below_10000_rejects_discount(async_client: AsyncClient, amount: str):
    headers = await _login_founder(async_client)
    order_id = await _create_order_with_price(async_client, headers, amount)

    res = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        json={"due_days": 14, "discount_lkr": 500.00},
        headers=headers,
    )
    assert res.status_code == 400, res.text
    assert "10,000" in res.json()["detail"]


@pytest.mark.asyncio
async def test_order_discount_must_be_less_than_subtotal(async_client: AsyncClient):
    headers = await _login_founder(async_client)
    order_id = await _create_order_with_price(async_client, headers, "15000.00")

    res = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        json={"due_days": 14, "discount_lkr": 15000.00},
        headers=headers,
    )
    assert res.status_code == 400, res.text
    assert "less than" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_quotation_above_10000_accepts_discount(async_client: AsyncClient):
    headers = await _login_founder(async_client)
    q_payload = {
        "customer_name": f"Quote Disc {uuid.uuid4().hex[:6]}",
        "customer_phone": "+94771234567",
        "customer_email": f"qdisc-{uuid.uuid4().hex[:6]}@example.com",
        "items": [
            {
                "title": "Large Prototype Batch",
                "material": "PETG",
                "layer_height_mm": 0.2,
                "filament_grams": 500.0,
                "estimated_hours": 10.0,
                "quantity": 1,
                "unit_price_lkr": 18000.00,
            }
        ],
    }
    q_res = await async_client.post("/api/v1/commercial/quotations", json=q_payload, headers=headers)
    assert q_res.status_code in (200, 201), q_res.text
    quote_id = q_res.json()["id"]

    rev = await async_client.patch(
        f"/api/v1/commercial/quotations/{quote_id}/revise-price",
        json={"final_amount_lkr": 18000.00},
        headers=headers,
    )
    assert rev.status_code == 200, rev.text

    inv_res = await async_client.post(
        f"/api/v1/commercial/quotations/{quote_id}/generate-invoice",
        json={"due_days": 14, "discount_lkr": 2000.00},
        headers=headers,
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    assert Decimal(str(inv["subtotal_lkr"])) == Decimal("18000.00")
    assert Decimal(str(inv["discount_lkr"])) == Decimal("2000.00")
    assert Decimal(str(inv["total_amount_lkr"])) == Decimal("16000.00")
