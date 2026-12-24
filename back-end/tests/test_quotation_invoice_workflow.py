"""Tests covering Quotation and Final Invoice clarification workflow."""
import pytest
from decimal import Decimal
from httpx import AsyncClient


async def get_founder_token(client: AsyncClient, email: str = "janitha@visioncraft.lk") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_1_guest_user_submits_3d_printing_request(async_client: AsyncClient):
    """Scenario 1: Guest user submits a 3D printing inquiry without registration."""
    resp = await async_client.post(
        "/api/v1/commercial/customer-request",
        json={
            "customer_name": "Guest Maker",
            "customer_phone": "0770001111",
            "customer_email": "guest.maker@example.com",
            "service_type": "3D_PRINTING",
            "title": "Enclosure Prototype",
            "description": "Black PLA enclosure for IoT device",
            "quantity": 3,
        },
    )
    assert resp.status_code == 201
    quote = resp.json()
    assert quote["customer_name"] == "Guest Maker"
    assert quote["quotation_number"].startswith("QT-")
    assert quote["status"] == "PENDING_REVIEW"
    assert quote["created_by_partner"] == "Guest Checkout"


@pytest.mark.asyncio
async def test_2_guest_user_submits_pcb_printing_request(async_client: AsyncClient):
    """Scenario 2: Guest user submits a PCB milling request."""
    resp = await async_client.post(
        "/api/v1/pcb/quotation",
        json={
            "board_name": "Amplifier_V1",
            "customer_name": "Audio Engineer",
            "customer_phone": "0772223333",
            "customer_email": "audio@example.com",
            "width_mm": 60.0,
            "length_mm": 80.0,
            "area_cm2": 48.0,
            "quantity": 2,
            "notes": "Single-sided milling with 0.4mm isolation",
        },
    )
    assert resp.status_code == 201
    quote = resp.json()
    assert quote["customer_name"] == "Audio Engineer"
    assert quote["quotation_number"].startswith("QT-")
    assert Decimal(str(quote["total_amount_lkr"])) > Decimal("0.00")
    assert "Notice: This quotation is an initial estimate" in quote["estimate_notice"]


@pytest.mark.asyncio
async def test_3_customer_submits_order(async_client: AsyncClient):
    """Scenario 3: Customer submits an order (not automatically an invoice)."""
    resp = await async_client.post(
        "/api/v1/pcb/order",
        json={
            "board_name": "LED_Matrix",
            "customer_name": "Kamal Wickrama",
            "customer_phone": "0713334444",
            "customer_email": "kamal@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    assert resp.status_code == 201
    order = resp.json()
    assert order["order_number"].startswith("ORD-")
    assert order["status"] == "QUEUED"
    assert order["payment_status"] == "UNPAID"
    # Order is not an invoice!
    assert order.get("invoice_id") is None
    assert Decimal(str(order["paid_amount_lkr"])) == Decimal("0.00")


@pytest.mark.asyncio
async def test_4_to_7_estimate_revision_and_approval_workflow(async_client: AsyncClient):
    """Scenarios 4-7: Initial estimate, Founder revises price, original estimate preserved, Customer approves."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Initial order with estimated price
    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "PrecisionBoard",
            "customer_name": "Dilshan Fernando",
            "customer_email": "dilshan@example.com",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": 100.0,
            "quantity": 1,
        },
    )
    order = order_resp.json()
    order_id = order["id"]
    initial_estimate = Decimal(str(order["total_amount_lkr"]))
    assert initial_estimate > Decimal("0.00")
    assert order["estimated_amount_lkr"] == str(initial_estimate)

    # 5. Founder reviews and revises price (e.g. toolpath complexity requires +500 LKR)
    revised_amount = initial_estimate + Decimal("500.00")
    rev_resp = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        headers=headers,
        json={
            "revised_amount_lkr": float(revised_amount),
            "revision_notes": "Added fine-pitch isolation pass surcharge of 500 LKR",
        },
    )
    assert rev_resp.status_code == 200
    rev_order = rev_resp.json()
    assert rev_order["status"] == "PRICE_REVISED"
    assert Decimal(str(rev_order["final_amount_lkr"])) == revised_amount

    # 6. Original estimated price preserved in history
    assert len(rev_order["price_revisions"]) >= 1
    rev_entry = rev_order["price_revisions"][0]
    assert Decimal(str(rev_entry["previous_amount_lkr"])) == initial_estimate
    assert Decimal(str(rev_entry["new_amount_lkr"])) == revised_amount
    assert "fine-pitch" in rev_entry["reason"]
    assert rev_entry["revised_by"] == "Janitha"

    # 7. Customer confirms price revision
    conf_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/customer-confirm-revision",
        headers=headers,
        json={"notes": "Agreed to revised amount"},
    )
    assert conf_resp.status_code == 200
    approved_order = conf_resp.json()
    assert approved_order["status"] == "QUEUED"
    assert Decimal(str(approved_order["final_amount_lkr"])) == revised_amount


@pytest.mark.asyncio
async def test_8_customer_rejects_price_revision(async_client: AsyncClient):
    """Scenario 8: Customer rejects price revision."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "ExpensiveBoard",
            "customer_name": "Rohan Perera",
            "customer_email": "rohan@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_resp.json()["id"]

    # Founder revises to higher price
    await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        headers=headers,
        json={"revised_amount_lkr": 5000.00, "revision_notes": "Rush job fee"},
    )

    # Customer rejects
    rej_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/customer-reject-revision",
        headers=headers,
        json={"notes": "Too expensive, cancel request"},
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_9_invoice_issued_only_after_approval(async_client: AsyncClient):
    """Scenario 9: Final invoice blocked if price is still pending approval."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "PendingBoard",
            "customer_name": "Unapproved Client",
            "customer_email": "client@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_resp.json()["id"]

    # Revise price -> status becomes PRICE_REVISED
    await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        headers=headers,
        json={"revised_amount_lkr": 1200.00, "revision_notes": "Surcharge"},
    )

    # Attempting to generate invoice while PRICE_REVISED must fail with 400
    inv_attempt = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        headers=headers,
        json={"due_days": 14},
    )
    assert inv_attempt.status_code == 400
    assert "pending customer approval" in inv_attempt.json()["detail"].lower()

    # Now approve revision
    await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/customer-confirm-revision",
        headers=headers,
        json={"notes": "Approved"},
    )

    # Now generating invoice succeeds
    inv_success = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        headers=headers,
        json={"due_days": 14},
    )
    assert inv_success.status_code == 201


@pytest.mark.asyncio
async def test_10_and_11_final_invoice_amount_and_prevent_duplicate_invoice(async_client: AsyncClient):
    """Scenarios 10 & 11: Final invoice amount matches agreed final price and duplicate invoice prevented."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_resp = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "FinalInvoiceBoard",
            "customer_name": "Chathura Dias",
            "customer_email": "chathura@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_resp.json()["id"]

    # Revise price to agreed 850.00
    await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        headers=headers,
        json={"revised_amount_lkr": 850.00, "revision_notes": "Agreed custom discount"},
    )
    await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/customer-confirm-revision",
        headers=headers,
        json={"notes": "Confirmed 850 LKR"},
    )

    # 10. Generate invoice -> must match 850.00
    inv_resp = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        headers=headers,
        json={"due_days": 14},
    )
    assert inv_resp.status_code == 201
    invoice = inv_resp.json()
    assert Decimal(str(invoice["total_amount_lkr"])) == Decimal("850.00")
    assert invoice["created_by_partner"] == "Janitha"

    # 11. Attempting duplicate invoice generation must fail with 400
    dup_inv = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        headers=headers,
        json={"due_days": 14},
    )
    assert dup_inv.status_code == 400
    assert "already been issued" in dup_inv.json()["detail"].lower()

