"""Tests for quote-only 3D printing pricing flow.

Verifies:
1. Guests & customers receive NO price, rate, cost, or formula fields from slicing APIs.
2. Quote requests created by guests/customers contain NO price fields before a founder quotes them.
3. Founders DO see the request details and internal suggested_price_lkr from grams.
4. Customer-supplied rate_per_gram overrides are ignored.
5. Unquoted 3D print requests cannot be paid, invoiced, or counted as income / PAID.
6. After a founder sets and sends the final price, the customer sees only that final price
   (internal rates, costs, suggested prices, and discounts stay hidden).
"""
from decimal import Decimal
import pytest
from httpx import AsyncClient

FORBIDDEN_BEFORE_QUOTE_KEYS = {
    "rate_per_gram_lkr",
    "calculated_price_lkr",
    "suggested_price_lkr",
    "suggested_unit_price_lkr",
    "estimated_price_lkr",
    "formula_applied",
    "subtotal_lkr",
    "discount_lkr",
    "total_amount_lkr",
    "estimated_amount_lkr",
    "final_amount_lkr",
    "unit_price_lkr",
    "total_price_lkr",
    "price_lkr",
    "paid_amount_lkr",
}

FORBIDDEN_INTERNAL_KEYS_ALWAYS = {
    "rate_per_gram_lkr",
    "suggested_price_lkr",
    "suggested_unit_price_lkr",
    "estimated_price_lkr",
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
        json={"email": email, "password": "CustomerPassword123!", "full_name": "Quote Customer"},
    )
    assert reg.status_code in (200, 201), reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CustomerPassword123!"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_guest_and_customer_slice_responses_contain_no_price_fields(async_client: AsyncClient):
    # 1. Guest slices sample cube (attempting to override rate_per_gram=1.0 is ignored)
    guest_res = await async_client.post(
        "/api/v1/3d-printing/sample-cube?size_mm=20.0&infill_percentage=20&material=PLA+&rate_per_gram=1.0"
    )
    assert guest_res.status_code == 200, guest_res.text
    guest_data = guest_res.json()
    assert Decimal(str(guest_data["filament_used_grams"])) > 0
    assert guest_data["estimated_duration_formatted"]
    assert _collect_keys(guest_data).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # 2. Registered customer slices sample cube -> still NO price fields
    cust_headers = await _register_and_login_customer(async_client, "slice-cust@example.com")
    cust_res = await async_client.post(
        "/api/v1/3d-printing/sample-cube?size_mm=20.0&infill_percentage=20&material=PLA+&rate_per_gram=1.0",
        headers=cust_headers,
    )
    assert cust_res.status_code == 200, cust_res.text
    cust_data = cust_res.json()
    assert _collect_keys(cust_data).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # 3. Customer listing slicing jobs -> NO price_lkr key
    jobs_res = await async_client.get("/api/v1/3d-printing/jobs", headers=cust_headers)
    assert jobs_res.status_code == 200, jobs_res.text
    assert _collect_keys(jobs_res.json()).isdisjoint({"price_lkr", "rate_per_gram_lkr", "calculated_price_lkr"})

    # 4. Founder slicing sample cube -> DOES see suggested_price_lkr & rate_per_gram_lkr
    founder_headers = await _login_founder(async_client)
    f_res = await async_client.post(
        "/api/v1/3d-printing/sample-cube?size_mm=20.0&infill_percentage=20&material=PLA+",
        headers=founder_headers,
    )
    assert f_res.status_code == 200, f_res.text
    f_data = f_res.json()
    assert Decimal(str(f_data["suggested_price_lkr"])) > 0
    assert Decimal(str(f_data["rate_per_gram_lkr"])) == Decimal("25.00")


@pytest.mark.asyncio
async def test_3d_quote_request_hides_prices_until_founder_quotes_and_blocks_unpriced_payment(async_client: AsyncClient):
    cust_email = "quote-flow@example.com"
    cust_headers = await _register_and_login_customer(async_client, cust_email)
    founder_headers = await _login_founder(async_client)

    # Customer slices model
    slice_res = await async_client.post(
        "/api/v1/3d-printing/sample-cube?size_mm=20.0&infill_percentage=20&material=PLA+",
        headers=cust_headers,
    )
    assert slice_res.status_code == 200
    job_id = slice_res.json()["job_id"]

    # Customer submits "Request a quote"
    q_res = await async_client.post(
        "/api/v1/commercial/quotations/from-slice",
        headers=cust_headers,
        json={
            "slicing_job_id": job_id,
            "customer_name": "Quote Customer",
            "customer_email": cust_email,
            "quantity": 2,
        },
    )
    assert q_res.status_code == 201, q_res.text
    q_customer = q_res.json()
    quote_id = q_customer["id"]
    assert q_customer["status"] == "PENDING_REVIEW"
    assert _collect_keys(q_customer).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # Portal my-quotations & get quotation by ID -> still NO price keys
    my_q = await async_client.get("/api/v1/commercial/my-quotations", headers=cust_headers)
    assert my_q.status_code == 200
    found_q = next(q for q in my_q.json() if q["id"] == quote_id)
    assert _collect_keys(found_q).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    one_q = await async_client.get(f"/api/v1/commercial/quotations/{quote_id}", headers=cust_headers)
    assert one_q.status_code == 200
    assert _collect_keys(one_q.json()).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    # Unquoted quotation cannot generate an invoice
    bad_inv = await async_client.post(
        f"/api/v1/commercial/quotations/{quote_id}/generate-invoice",
        headers=founder_headers,
    )
    assert bad_inv.status_code == 400

    # Founder sees request with file, material, quantity, grams, print time, and internal suggested price
    f_q = (await async_client.get(f"/api/v1/commercial/quotations/{quote_id}", headers=founder_headers)).json()
    tech = f_q["technical_details"]
    assert tech["cad_filename"]
    assert tech["material"] == "PLA+"
    assert tech["quantity"] == 2
    assert Decimal(str(tech["filament_grams"])) > 0
    assert tech["estimated_duration_formatted"]
    assert Decimal(str(tech["suggested_price_lkr"])) > 0

    # Founder sets and sends final price (different from suggested)
    send_res = await async_client.patch(
        f"/api/v1/commercial/quotations/{quote_id}/revise-price",
        headers=founder_headers,
        json={"revised_amount_lkr": "1750.00", "revision_notes": "Custom finishing included"},
    )
    assert send_res.status_code == 200, send_res.text
    assert send_res.json()["status"] == "PRICE_REVISED"

    # Now customer CAN see final price, while internal rates/suggested/discounts remain hidden
    after_q = (await async_client.get(f"/api/v1/commercial/quotations/{quote_id}", headers=cust_headers)).json()
    assert Decimal(str(after_q["final_amount_lkr"])) == Decimal("1750.00")
    assert Decimal(str(after_q["total_amount_lkr"])) == Decimal("1750.00")
    assert _collect_keys(after_q).isdisjoint(FORBIDDEN_INTERNAL_KEYS_ALWAYS)

    # Unpriced 3D order request cannot show as PAID, count as income, or accept payment
    ord_res = await async_client.post(
        "/api/v1/commercial/orders/from-slice",
        headers=cust_headers,
        json={
            "slicing_job_id": job_id,
            "customer_name": "Quote Customer",
            "customer_email": cust_email,
            "quantity": 1,
        },
    )
    assert ord_res.status_code == 201, ord_res.text
    ord_cust = ord_res.json()
    assert ord_cust["payment_status"] == "UNPAID"
    assert _collect_keys(ord_cust).isdisjoint(FORBIDDEN_BEFORE_QUOTE_KEYS)

    founders = (await async_client.get("/api/v1/founders", headers=founder_headers)).json()
    pay_res = await async_client.post(
        f"/api/v1/commercial/orders/{ord_cust['id']}/record-payment",
        headers=founder_headers,
        json={"amount": "100.00", "collected_by_founder_id": founders[0]["id"], "payment_method": "Cash"},
    )
    assert pay_res.status_code == 400
