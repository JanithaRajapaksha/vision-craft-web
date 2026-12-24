"""Tests covering Security, Authentication boundaries, and Role Permissions."""
import pytest
from httpx import AsyncClient


async def get_founder_token(client: AsyncClient, email: str = "janitha@visioncraft.lk") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


async def create_and_login_customer(client: AsyncClient, email: str = "customer1@example.com") -> str:
    # Register customer
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "CustomerPassword123!",
            "full_name": "Test Customer",
            "phone": "0771112222",
        },
    )
    assert reg_res.status_code in [200, 201]
    # Login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CustomerPassword123!"},
    )
    assert login_res.status_code == 200
    return login_res.json()["access_token"]


@pytest.mark.asyncio
async def test_1_guest_user_can_access_public_endpoints(async_client: AsyncClient):
    """Scenario 1: Guest users can freely access public pricing and sample board calculation."""
    # Milling rate info
    rate_res = await async_client.get("/api/v1/pcb/settings/milling-rate")
    assert rate_res.status_code == 200

    # Sample board calculation
    sample_res = await async_client.post("/api/v1/pcb/sample-board")
    assert sample_res.status_code == 200


@pytest.mark.asyncio
async def test_2_guest_user_can_submit_order_requests(async_client: AsyncClient):
    """Scenario 2: Unauthenticated guest users can submit 3D printing and PCB orders."""
    # Guest PCB order
    pcb_res = await async_client.post(
        "/api/v1/pcb/order",
        json={
            "board_name": "GuestRobotics",
            "customer_name": "Anonymous Builder",
            "customer_phone": "0775556666",
            "customer_email": "anon@example.com",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    assert pcb_res.status_code == 201
    assert pcb_res.json()["order_number"].startswith("ORD-")

    # Guest 3D request
    req_res = await async_client.post(
        "/api/v1/commercial/customer-request",
        json={
            "customer_name": "Anonymous Maker",
            "customer_phone": "0775557777",
            "service_type": "3D_PRINTING",
            "title": "Gearbox Part",
            "quantity": 1,
        },
    )
    assert req_res.status_code == 201


@pytest.mark.asyncio
async def test_3_guest_blocked_from_founder_accounting_and_settlements(async_client: AsyncClient):
    """Scenario 3: Unauthenticated guests are blocked from internal founder and financial ledgers."""
    # No auth header
    settle_res = await async_client.get("/api/v1/founders/settlements")
    assert settle_res.status_code in [401, 403]

    inc_exp_res = await async_client.get("/api/v1/accounting/income-expenses")
    assert inc_exp_res.status_code in [401, 403]

    journal_res = await async_client.get("/api/v1/accounting/journal")
    assert journal_res.status_code in [401, 403]


@pytest.mark.asyncio
async def test_4_guest_cannot_view_orders_dashboard(async_client: AsyncClient):
    """Scenario 4: Guests cannot view all customer orders or the internal orders dashboard."""
    orders_res = await async_client.get("/api/v1/commercial/orders")
    assert orders_res.status_code in [401, 403]


@pytest.mark.asyncio
async def test_5_customer_can_view_own_orders_only(async_client: AsyncClient):
    """Scenario 5: Registered customer can only retrieve their own orders."""
    cust_token = await create_and_login_customer(async_client, "kasun@customer.lk")
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    founder_token = await get_founder_token(async_client)
    founder_headers = {"Authorization": f"Bearer {founder_token}"}

    # Create order for Kasun
    await async_client.post(
        "/api/v1/pcb/order",
        headers=cust_headers,
        json={
            "board_name": "KasunBoard",
            "customer_name": "Kasun",
            "customer_email": "kasun@customer.lk",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )

    # Create order for someone else
    await async_client.post(
        "/api/v1/pcb/order",
        headers=founder_headers,
        json={
            "board_name": "OtherBoard",
            "customer_name": "Other Person",
            "customer_email": "other@company.lk",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )

    # Customer queries their own orders
    my_orders_res = await async_client.get("/api/v1/commercial/orders/my-orders", headers=cust_headers)
    assert my_orders_res.status_code == 200
    my_orders = my_orders_res.json()
    assert len(my_orders) == 1
    assert my_orders[0]["customer_email"] == "kasun@customer.lk"


@pytest.mark.asyncio
async def test_6_customer_cannot_modify_order_prices(async_client: AsyncClient):
    """Scenario 6: Customers cannot arbitrarily modify order prices (only founders)."""
    cust_token = await create_and_login_customer(async_client, "hacker@customer.lk")
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=cust_headers,
        json={
            "board_name": "TestBoard",
            "customer_name": "Hacker",
            "customer_email": "hacker@customer.lk",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_res.json()["id"]

    # Customer attempts to revise price to 1.00 LKR
    revise_res = await async_client.patch(
        f"/api/v1/commercial/orders/{order_id}/revise-price",
        headers=cust_headers,
        json={"revised_amount_lkr": 1.00, "revision_notes": "Fake discount"},
    )
    assert revise_res.status_code == 403


@pytest.mark.asyncio
async def test_7_customer_cannot_issue_invoices(async_client: AsyncClient):
    """Scenario 7: Customers cannot generate or issue official invoices."""
    cust_token = await create_and_login_customer(async_client, "normal@customer.lk")
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    order_res = await async_client.post(
        "/api/v1/pcb/order",
        headers=cust_headers,
        json={
            "board_name": "InvoiceTestBoard",
            "customer_name": "Normal User",
            "customer_email": "normal@customer.lk",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    order_id = order_res.json()["id"]

    inv_res = await async_client.post(
        f"/api/v1/commercial/orders/{order_id}/generate-invoice",
        headers=cust_headers,
        json={"due_days": 14},
    )
    assert inv_res.status_code == 403


@pytest.mark.asyncio
async def test_8_only_founders_can_access_accounting_and_rate_configuration(async_client: AsyncClient):
    """Scenario 8: Only authorized founders can configure business rates and access settlements."""
    cust_token = await create_and_login_customer(async_client, "regular@customer.lk")
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    # Customer tries to update internal milling rate
    rate_put = await async_client.put(
        "/api/v1/pcb/settings/milling-rate",
        headers=cust_headers,
        json={"milling_rate_per_cm2_lkr": 5.00},
    )
    assert rate_put.status_code == 403

    # Customer tries to access founder settlements overview
    settle_get = await async_client.get("/api/v1/founders/settlements", headers=cust_headers)
    assert settle_get.status_code == 403

