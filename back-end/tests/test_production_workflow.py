"""Tests covering Production actions, workflow transitions, and payment status display."""
import pytest
import struct
from decimal import Decimal
from httpx import AsyncClient


def create_cube_bytes(size: float = 20.0) -> bytes:
    triangles = [
        ((0, 0, 0), (size, size, 0), (size, 0, 0)),
        ((0, 0, 0), (0, size, 0), (size, size, 0)),
        ((0, 0, size), (size, 0, size), (size, size, size)),
        ((0, 0, size), (size, size, size), (0, size, size)),
        ((0, 0, 0), (size, 0, 0), (size, 0, size)),
        ((0, 0, 0), (size, 0, size), (0, 0, size)),
        ((0, size, 0), (size, size, size), (size, size, 0)),
        ((0, size, 0), (0, size, size), (size, size, size)),
        ((0, 0, 0), (0, size, size), (0, size, 0)),
        ((0, 0, 0), (0, 0, size), (0, size, size)),
        ((size, 0, 0), (size, size, size), (size, size, 0)),
        ((size, 0, 0), (size, 0, size), (size, size, size)),
    ]
    raw = bytearray(b"\x00" * 80)
    raw.extend(struct.pack("<I", len(triangles)))
    for v1, v2, v3 in triangles:
        raw.extend(struct.pack("<3f", 0.0, 0.0, 0.0))
        raw.extend(struct.pack("<3f", *v1))
        raw.extend(struct.pack("<3f", *v2))
        raw.extend(struct.pack("<3f", *v3))
        raw.extend(struct.pack("<H", 0))
    return bytes(raw)


async def get_founder_token(client: AsyncClient, email: str = "janitha@visioncraft.lk") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_1_3d_printing_order_marked_done_printing(async_client: AsyncClient):
    """Scenario 1: 3D printing order moves from QUEUED to Done Printing (COMPLETED)."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Upload & slice model
    cube = create_cube_bytes(25.0)
    slice_res = await async_client.post(
        "/api/v1/3d-printing/upload-and-slice",
        files={"file": ("bracket.stl", cube, "application/octet-stream")},
        data={"layer_height": "0.20", "infill_percentage": "20", "material": "PLA+", "rate_per_gram": "25.0"},
        headers=headers,
    )
    assert slice_res.status_code == 200
    job_id = slice_res.json()["job_id"]

    # 2. Queue 3D printing order
    order_res = await async_client.post(
        "/api/v1/commercial/orders/from-slice",
        headers=headers,
        json={
            "slicing_job_id": job_id,
            "customer_name": "RoboClub",
            "customer_phone": "0771231234",
            "quantity": 1,
            "assigned_partner": "Janitha",
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()
    order_id = order["id"]
    assert order["status"] == "QUEUED"

    # Action: Done Printing (COMPLETED)
    status_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "COMPLETED"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_2_pcb_milling_order_marked_done_milling(async_client: AsyncClient):
    """Scenario 2: PCB milling order moves from QUEUED to Done Milling (COMPLETED)."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "CNC_Done_Test",
            "customer_name": "Hardware Dev",
            "customer_phone": "0774445555",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    # Action: Done Milling (COMPLETED)
    status_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "COMPLETED"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_3_order_marked_delivered_after_production_completes(async_client: AsyncClient):
    """Scenario 3: Order can be marked Delivered once COMPLETED."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "DeliveryBoard",
            "customer_name": "Delivery Customer",
            "customer_phone": "0777778888",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_res.json()["id"]

    # First mark COMPLETED (Done Milling)
    await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "COMPLETED"},
    )

    # Then mark DELIVERED
    deliv_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "DELIVERED"},
    )
    assert deliv_res.status_code == 200
    assert deliv_res.json()["status"] == "DELIVERED"


@pytest.mark.asyncio
async def test_4_marking_delivered_before_completed_is_blocked(async_client: AsyncClient):
    """Scenario 4: Marking DELIVERED before COMPLETED is strictly blocked unless overridden."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "PrematureDelivery",
            "customer_name": "Impatient Client",
            "customer_phone": "0779990000",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_res.json()["id"]
    assert order_res.json()["status"] == "QUEUED"

    # Attempt to mark DELIVERED directly without completion -> Must fail with 400
    blocked_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "DELIVERED", "override_workflow": False},
    )
    assert blocked_res.status_code == 400
    assert "cannot mark order as delivered before" in blocked_res.json()["detail"].lower()

    # Authorized founder override allows direct bypass if explicitly requested
    override_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/status",
        headers=headers,
        json={"status": "DELIVERED", "override_workflow": True},
    )
    assert override_res.status_code == 200
    assert override_res.json()["status"] == "DELIVERED"


@pytest.mark.asyncio
async def test_5_payment_status_display_accuracy(async_client: AsyncClient):
    """Scenario 5: Payment status accuracy across UNPAID, PARTIALLY_PAID, and PAID transitions."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "PaymentStatusTest",
            "customer_name": "Accounting Client",
            "customer_phone": "0771113333",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": 100.0,
            "quantity": 1,
        },
    )
    order = order_res.json()
    order_id = order["id"]
    total_amount = Decimal(str(order["total_amount_lkr"]))

    # Step 1: Initial state is UNPAID
    assert order["payment_status"] == "UNPAID"
    assert Decimal(str(order["paid_amount_lkr"])) == Decimal("0.00")

    # Generate invoice
    await async_client.post(f"/api/v1/commercial/orders/{order_id}/generate-invoice", headers=headers)

    # Step 2: Partial payment of 600 LKR
    p1 = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": 600.00,
            "payment_method": "Bank Transfer",
            "collected_by_partner": "Lalitha",
        },
    )
    assert p1.status_code == 200
    p1_data = p1.json()
    assert p1_data["payment_status"] == "PARTIALLY_PAID"
    assert Decimal(str(p1_data["paid_amount_lkr"])) == Decimal("600.00")

    # Step 3: Complete payment
    remaining = float(total_amount - Decimal("600.00"))
    p2 = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": remaining,
            "payment_method": "Cash",
            "collected_by_partner": "Janitha",
        },
    )
    assert p2.status_code == 200
    p2_data = p2.json()
    assert p2_data["payment_status"] == "PAID"
    assert Decimal(str(p2_data["paid_amount_lkr"])) == total_amount


@pytest.mark.asyncio
async def test_6_paid_order_displays_collector_name(async_client: AsyncClient):
    """Scenario 6: Paid order displays collector founder name and payment metadata."""
    token = await get_founder_token(async_client, "melanka@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=headers,
        json={
            "board_name": "CollectorAuditBoard",
            "customer_name": "Audit Customer",
            "customer_phone": "0778889999",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_res.json()["id"]
    total = float(order_res.json()["total_amount_lkr"])

    await async_client.post(f"/api/v1/commercial/orders/{order_id}/generate-invoice", headers=headers)

    pay_res = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/record-payment",
        headers=headers,
        json={
            "amount_paid_lkr": total,
            "payment_method": "Cash",
            "collected_by_partner": "Melanka",
            "notes": "Direct cash collected at workshop",
        },
    )
    assert pay_res.status_code == 200
    paid_order = pay_res.json()
    assert paid_order["payment_status"] == "PAID"
    assert paid_order["payment_collected_by"] == "Melanka"
    assert paid_order["payment_method"] == "Cash"
    assert paid_order["paid_at"] is not None

