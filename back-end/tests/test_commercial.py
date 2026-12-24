"""Tests for Commercial Module: Quotations and Orders from Sliced Models."""
import struct
from decimal import Decimal
import pytest
from httpx import AsyncClient


def create_cube_bytes(size: float = 20.0) -> bytes:
    triangles = [
        ((0,0,0), (size,0,0), (size,size,0)),
        ((0,0,0), (size,size,0), (0,size,0)),
        ((0,0,size), (size,size,size), (size,0,size)),
        ((0,0,size), (0,size,size), (size,size,size)),
        ((0,0,0), (size,0,size), (size,0,0)),
        ((0,0,0), (0,0,size), (size,0,size)),
        ((0,size,0), (size,size,0), (size,size,size)),
        ((0,size,0), (size,size,size), (0,size,size)),
        ((0,0,0), (0,size,0), (0,size,size)),
        ((0,0,0), (0,size,size), (0,0,size)),
        ((size,0,0), (size,size,size), (size,size,0)),
        ((size,0,0), (size,0,size), (size,size,size)),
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


@pytest.mark.asyncio
async def test_create_quotation_and_order_from_sliced_stl(async_client: AsyncClient):
    # 1. Login
    login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "janitha@visioncraft.lk", "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Slice a model
    cube = create_cube_bytes(20.0)
    upload_res = await async_client.post(
        "/api/v1/3d-printing/upload-and-slice",
        files={"file": ("bracket_v1.stl", cube, "application/octet-stream")},
        data={"layer_height": "0.20", "infill_percentage": "20", "material": "PLA+", "rate_per_gram": "25.0"},
        headers=headers,
    )
    assert upload_res.status_code == 200
    sliced = upload_res.json()
    job_id = sliced["job_id"]
    unit_price = Decimal(str(sliced["calculated_price_lkr"]))

    # 3. Create Quotation from Slicing Job with Quantity 3
    quote_payload = {
        "slicing_job_id": job_id,
        "customer_name": "Kasun Perera",
        "customer_phone": "+94 77 123 4567",
        "customer_email": "kasun@robotics.lk",
        "quantity": 3,
        "notes": "Urgent prototype bracket, black PLA+.",
        "created_by_partner": "Janitha",
    }
    quote_res = await async_client.post(
        "/api/v1/commercial/quotations/from-slice",
        json=quote_payload,
        headers=headers,
    )
    assert quote_res.status_code == 201, f"Failed: {quote_res.text}"
    quote = quote_res.json()
    assert quote["quotation_number"].startswith("QT-")
    assert quote["customer_name"] == "Kasun Perera"
    assert Decimal(str(quote["total_amount_lkr"])) == unit_price * 3
    assert len(quote["items"]) == 1
    assert quote["items"][0]["quantity"] == 3
    assert Decimal(str(quote["items"][0]["unit_price_lkr"])) == unit_price
    assert quote["status"] == "DRAFT"

    # 4. List Quotations
    quotes_list = await async_client.get("/api/v1/commercial/quotations", headers=headers)
    assert quotes_list.status_code == 200
    assert len(quotes_list.json()) >= 1

    # 5. Create Order directly from Slicing Job with Quantity 2
    order_payload = {
        "slicing_job_id": job_id,
        "customer_name": "Kasun Perera",
        "customer_phone": "+94 77 123 4567",
        "quantity": 2,
        "notes": "Immediate production run",
        "assigned_partner": "Janitha",
    }
    order_res = await async_client.post(
        "/api/v1/commercial/orders/from-slice",
        json=order_payload,
        headers=headers,
    )
    assert order_res.status_code == 201, f"Failed: {order_res.text}"
    order = order_res.json()
    assert order["order_number"].startswith("ORD-")
    assert order["status"] == "QUEUED"
    assert Decimal(str(order["total_amount_lkr"])) == unit_price * 2
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 2

    # 6. List Orders
    orders_list = await async_client.get("/api/v1/commercial/orders", headers=headers)
    assert orders_list.status_code == 200
    assert len(orders_list.json()) >= 1


@pytest.mark.asyncio
async def test_customer_portal_isolation(async_client: AsyncClient):
    # 1. Register customer A
    reg_a = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "customer_a@example.com",
            "password": "Password123!",
            "full_name": "Customer Alpha",
            "phone": "+94711111111",
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # 2. Register customer B
    reg_b = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "customer_b@example.com",
            "password": "Password123!",
            "full_name": "Customer Beta",
            "phone": "+94722222222",
        },
    )
    assert reg_b.status_code == 201
    token_b = reg_b.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 3. Customer A submits a quotation request
    req_res = await async_client.post(
        "/api/v1/commercial/customer-request",
        json={
            "service_type": "3D_PRINTING",
            "title": "Drone Propeller Guard Prototype",
            "description": "Black PETG, 4 pieces required with 40% infill.",
            "quantity": 4,
        },
        headers=headers_a,
    )
    assert req_res.status_code == 201
    quote_a = req_res.json()
    assert quote_a["customer_email"] == "customer_a@example.com"
    quote_a_id = quote_a["id"]

    # 4. Customer A checks my-quotations -> sees 1 quote
    my_quotes_a = await async_client.get("/api/v1/commercial/my-quotations", headers=headers_a)
    assert my_quotes_a.status_code == 200
    assert any(q["id"] == quote_a_id for q in my_quotes_a.json())

    # 5. Customer B checks my-quotations -> sees 0 quotes (strictly isolated!)
    my_quotes_b = await async_client.get("/api/v1/commercial/my-quotations", headers=headers_b)
    assert my_quotes_b.status_code == 200
    assert not any(q["id"] == quote_a_id for q in my_quotes_b.json())

    # 6. Customer B tries to view Customer A's quote directly -> 403 Forbidden!
    forbidden_res = await async_client.get(f"/api/v1/commercial/quotations/{quote_a_id}", headers=headers_b)
    assert forbidden_res.status_code == 403


@pytest.mark.asyncio
async def test_quotation_estimate_revision_and_invoice_workflow(async_client: AsyncClient):
    # 1. Login Founder & Register Customer
    founder_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "janitha@visioncraft.lk", "password": "Password123!"},
    )
    founder_token = founder_login.json()["access_token"]
    founder_headers = {"Authorization": f"Bearer {founder_token}"}

    cust_reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "dilshan@autotech.lk", "password": "Password123!", "full_name": "Dilshan Gamage"},
    )
    cust_token = cust_reg.json()["access_token"]
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    # 2. Slice a model & create initial Estimate Quotation
    cube = create_cube_bytes(20.0)
    upload_res = await async_client.post(
        "/api/v1/3d-printing/upload-and-slice",
        files={"file": ("bracket_v2.stl", cube, "application/octet-stream")},
        data={"layer_height": "0.20", "infill_percentage": "20", "material": "PLA+", "rate_per_gram": "25.0"},
        headers=cust_headers,
    )
    job_id = upload_res.json()["job_id"]

    quote_res = await async_client.post(
        "/api/v1/commercial/quotations/from-slice",
        json={
            "slicing_job_id": job_id,
            "customer_name": "Dilshan Gamage",
            "customer_email": "dilshan@autotech.lk",
            "quantity": 2,
        },
        headers=cust_headers,
    )
    assert quote_res.status_code == 201
    quote = quote_res.json()
    quote_id = quote["id"]
    estimated_amount = Decimal(str(quote["estimated_amount_lkr"]))
    assert estimated_amount > 0
    assert "initial estimate" in quote["estimate_notice"].lower()
    assert quote["status"] == "DRAFT"

    # 3. Customer accepts initial estimate
    accept_est_res = await async_client.post(
        f"/api/v1/commercial/quotations/{quote_id}/accept-estimate",
        headers=cust_headers,
    )
    assert accept_est_res.status_code == 200
    assert accept_est_res.json()["status"] == "ESTIMATE_ACCEPTED"

    # 4. Founder reviews machining conditions and revises price (e.g. specialized micro-infill)
    revised_amount = (estimated_amount * Decimal("1.20")).quantize(Decimal("0.01"))
    revise_res = await async_client.patch(
        f"/api/v1/commercial/quotations/{quote_id}/revise-price",
        json={
            "final_amount_lkr": float(revised_amount),
            "price_revision_notes": "Required 0.1mm micro-layering and high-temp annealing.",
        },
        headers=founder_headers,
    )
    assert revise_res.status_code == 200
    revised_quote = revise_res.json()
    assert revised_quote["status"] == "PRICE_REVISED"
    assert Decimal(str(revised_quote["final_amount_lkr"])) == revised_amount

    # 5. Customer approves the revised final price
    confirm_res = await async_client.post(
        f"/api/v1/commercial/quotations/{quote_id}/customer-confirm-revision",
        json={"confirmed": True, "notes": "Approved with technical annealing."},
        headers=cust_headers,
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "CONFIRMED"

    # 6. Founder generates the Official Final Invoice
    invoice_res = await async_client.post(
        f"/api/v1/commercial/quotations/{quote_id}/generate-invoice",
        json={"due_days": 14, "notes": "Payment due upon collection."},
        headers=founder_headers,
    )
    assert invoice_res.status_code == 201
    invoice = invoice_res.json()
    assert invoice["invoice_number"].startswith("INV-")
    assert Decimal(str(invoice["total_amount_lkr"])) == revised_amount
    assert invoice["status"] == "ISSUED"

    # 7. Customer views their issued invoices
    my_invoices = await async_client.get("/api/v1/commercial/my-invoices", headers=cust_headers)
    assert my_invoices.status_code == 200
    assert any(inv["id"] == invoice["id"] for inv in my_invoices.json())



