"""Tests covering Single-Sided PCB printing, internal rate configuration, and area accuracy."""
import pytest
import io
import zipfile
from decimal import Decimal
from httpx import AsyncClient
from app.modules.pcb.gerber_engine import GerberEngine


async def get_founder_token(client: AsyncClient, email: str = "janitha@visioncraft.lk") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_1_single_sided_pcb_upload_accepted(async_client: AsyncClient):
    """Scenario 1: Single-sided PCB upload is parsed and accepted successfully."""
    sample_zip = GerberEngine.generate_sample_pcb_package()
    files = {"files": ("benchmark_pcb.zip", sample_zip, "application/zip")}

    resp = await async_client.post("/api/v1/pcb/upload-and-analyze", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["layer_count"] == 1
    assert "Single-Sided" in data["formula_applied"]
    assert data["width_mm"] == 50.0
    assert data["length_mm"] == 50.0
    assert data["area_cm2"] == 25.0


@pytest.mark.asyncio
async def test_2_double_sided_pcb_upload_rejected_with_clear_error(async_client: AsyncClient):
    """Scenario 2: Double-sided PCB upload (containing bottom copper .gbl) is rejected."""
    # Create ZIP with top and bottom copper layers
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("board.gm1", "G04 Board Outline*\n%FSLAX24Y24*%\n%MOIN*%\nG01*\nX0Y0D02*\nX500000Y0D01*\nX500000Y500000D01*\nX0Y500000D01*\nX0Y0D01*\nM02*")
        zf.writestr("board.gtl", "G04 Top Copper*\n%FSLAX24Y24*%\n%MOIN*%\nM02*")
        zf.writestr("board.gbl", "G04 Bottom Copper (Double Sided)*\n%FSLAX24Y24*%\n%MOIN*%\nM02*")
        zf.writestr("board.drl", "M48\nMETRIC,TZ\nT01C0.8\n%\nT01\nX10000Y10000\nM30")
    double_sided_zip = buf.getvalue()

    files = {"files": ("double_sided_board.zip", double_sided_zip, "application/zip")}
    resp = await async_client.post("/api/v1/pcb/upload-and-analyze", files=files)
    assert resp.status_code == 400
    err_detail = resp.json()["detail"]
    assert "single-sided pcbs" in err_detail.lower()
    assert "double-sided pcb" in err_detail.lower()


@pytest.mark.asyncio
async def test_3_milling_rate_per_cm2_uses_internal_configured_rate(async_client: AsyncClient):
    """Scenario 3: Milling rate uses internal configured business setting (15.00 LKR/cm² default)."""
    resp = await async_client.get("/api/v1/pcb/settings/milling-rate")
    assert resp.status_code == 200
    data = resp.json()
    assert Decimal(str(data["milling_rate_per_cm2_lkr"])) == Decimal("15.00")
    assert "Single-Sided" in data["manufacturing_mode"]


@pytest.mark.asyncio
async def test_4_customer_cannot_override_internal_milling_rate(async_client: AsyncClient):
    """Scenario 4: Customer cannot submit a lower rate to game the pricing calculation."""
    # Pass a rogue rate of 1.00 LKR/cm²
    resp = await async_client.post(
        "/api/v1/pcb/sample-board",
        params={"rate_per_cm2_lkr": "1.00", "pcb_thickness_mm": 1.6},
    )
    assert resp.status_code == 200
    data = resp.json()
    # Rate must stay at internally configured 15.00 LKR/cm²
    assert Decimal(str(data["rate_per_cm2_lkr"])) == Decimal("15.00")


@pytest.mark.asyncio
async def test_5_rate_change_affects_future_quotes_only(async_client: AsyncClient):
    """Scenario 5: Changing the milling rate updates future quotes while leaving existing quotes untouched."""
    token = await get_founder_token(async_client, "janitha@visioncraft.lk")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create quote at original rate (15 LKR/cm²) for 100 cm² -> 1500 LKR
    q1_resp = await async_client.post(
        "/api/v1/pcb/quotation",
        headers=headers,
        json={
            "board_name": "BeforeRateChange",
            "customer_name": "First Quote Client",
            "customer_email": "first@example.com",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": 100.0,
            "quantity": 1,
        },
    )
    assert q1_resp.status_code == 201
    q1_id = q1_resp.json()["id"]
    q1_amount = Decimal(str(q1_resp.json()["total_amount_lkr"]))
    assert q1_amount == Decimal("1500.00")

    # 2. Founder changes milling rate to 20.00 LKR/cm²
    rate_resp = await async_client.put(
        "/api/v1/pcb/settings/milling-rate",
        headers=headers,
        json={"milling_rate_per_cm2_lkr": 20.00},
    )
    assert rate_resp.status_code == 200
    assert Decimal(str(rate_resp.json()["milling_rate_per_cm2_lkr"])) == Decimal("20.00")

    # 3. Create second quote for identical 100 cm² board -> must use new rate (100 * 20 = 2000 LKR)
    q2_resp = await async_client.post(
        "/api/v1/pcb/quotation",
        headers=headers,
        json={
            "board_name": "AfterRateChange",
            "customer_name": "Second Quote Client",
            "customer_email": "second@example.com",
            "width_mm": 100.0,
            "length_mm": 100.0,
            "area_cm2": 100.0,
            "quantity": 1,
        },
    )
    assert q2_resp.status_code == 201
    q2_amount = Decimal(str(q2_resp.json()["total_amount_lkr"]))
    assert q2_amount == Decimal("2000.00")

    # 4. Check existing quote (q1) remains untouched at 1500 LKR
    q1_check = await async_client.get(f"/api/v1/commercial/quotations/{q1_id}", headers=headers)
    assert q1_check.status_code == 200
    assert Decimal(str(q1_check.json()["total_amount_lkr"])) == Decimal("1500.00")


@pytest.mark.asyncio
async def test_6_area_calculation_accuracy(async_client: AsyncClient):
    """Scenario 6: Dimensions and surface area in cm² are calculated accurately."""
    sample_zip = GerberEngine.generate_sample_pcb_package()
    extracted = GerberEngine.identify_and_extract_files(sample_zip, "Benchmark.zip")

    analysis = GerberEngine.analyze_pcb_package(
        files=extracted,
        rate_per_cm2_lkr=Decimal("15.00"),
        pcb_thickness_mm=1.6,
    )

    # 50.0 mm x 50.0 mm = 2500 mm² = 25.0 cm²
    assert analysis["width_mm"] == 50.0
    assert analysis["length_mm"] == 50.0
    expected_area_cm2 = round((50.0 * 50.0) / 100.0, 2)
    assert analysis["area_cm2"] == expected_area_cm2
    assert analysis["layer_count"] == 1

