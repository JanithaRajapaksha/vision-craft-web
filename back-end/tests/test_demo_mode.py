"""Tests for centralized environment config, DEMO_MODE protection, and print queue isolation."""
import pytest
from httpx import AsyncClient
from app.config import Settings, settings
from app.core.demo import DEMO_SLICING_JOB_STATUS, SAMPLE_PCB_BOARD_NAME


def test_settings_environment_and_demo_mode_defaults():
    dev = Settings(ENVIRONMENT="development", DEMO_MODE=None, _env_file=None)
    assert dev.is_development is True
    assert dev.is_production is False
    assert dev.is_demo_mode is True

    dev_off = Settings(ENVIRONMENT="development", DEMO_MODE="false", _env_file=None)
    assert dev_off.is_demo_mode is False

    staging = Settings(ENVIRONMENT="staging", DEMO_MODE=None, _env_file=None)
    assert staging.is_staging is True
    assert staging.is_demo_mode is False

    staging_on = Settings(ENVIRONMENT="staging", DEMO_MODE="true", _env_file=None)
    assert staging_on.is_staging is True
    assert staging_on.is_demo_mode is True

    # Safety invariant: production ALWAYS forces DEMO_MODE=False
    prod = Settings(ENVIRONMENT="production", DEMO_MODE="true", _env_file=None)
    assert prod.is_production is True
    assert prod.DEMO_MODE is False
    assert prod.is_demo_mode is False


@pytest.mark.asyncio
async def test_health_and_config_endpoints(async_client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEMO_MODE", False)

    health = await async_client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["environment"] == "production"
    assert health.json()["demo_mode"] is False

    cfg = await async_client.get("/api/v1/config")
    assert cfg.status_code == 200
    data = cfg.json()
    assert data["demo_mode"] is False
    assert data["features"]["demo_login"] is False
    assert data["features"]["sample_3d_model"] is False
    assert data["features"]["sample_pcb_board"] is False
    assert data["features"]["dev_shortcuts"] is False


@pytest.mark.asyncio
async def test_demo_endpoints_blocked_when_demo_mode_disabled(async_client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEMO_MODE", False)

    res_cube = await async_client.post("/api/v1/3d-printing/sample-cube")
    assert res_cube.status_code == 403

    res_board = await async_client.post("/api/v1/pcb/sample-board")
    assert res_board.status_code == 403

    res_reset = await async_client.post("/api/v1/system/resources/reset")
    assert res_reset.status_code == 403


@pytest.mark.asyncio
async def test_demo_sample_cube_cannot_enter_production_print_queue(async_client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "DEMO_MODE", True)

    cube_res = await async_client.post("/api/v1/3d-printing/sample-cube?size_mm=20.0")
    assert cube_res.status_code == 200, cube_res.text
    job_id = cube_res.json()["job_id"]

    order_res = await async_client.post(
        "/api/v1/commercial/orders/from-slice",
        json={
            "slicing_job_id": job_id,
            "customer_name": "Test Customer",
            "customer_email": "test@example.com",
            "quantity": 1,
        },
    )
    assert order_res.status_code == 400
    assert "production print queue" in order_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_demo_pcb_board_cannot_enter_production_print_queue(async_client: AsyncClient):
    pcb_res = await async_client.post(
        "/api/v1/pcb/order",
        json={
            "board_name": SAMPLE_PCB_BOARD_NAME,
            "customer_name": "Test Customer",
            "customer_phone": "0771234567",
            "width_mm": 50.0,
            "length_mm": 50.0,
            "area_cm2": 25.0,
            "quantity": 1,
        },
    )
    assert pcb_res.status_code == 400
    assert "production print queue" in pcb_res.json()["detail"].lower()
