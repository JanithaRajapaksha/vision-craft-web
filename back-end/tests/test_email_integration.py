"""Tests for Gmail SMTP email integration (quotations, invoices, logs, security)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import smtplib
from unittest.mock import MagicMock, patch
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email import (
    EmailConfigurationError,
    EmailDeliveryError,
    EmailMessageData,
    EmailService,
    GmailSMTPProvider,
)
from app.core.security import create_access_token, get_password_hash
from app.modules.auth.models import User, UserRole
from app.modules.commercial.models import (
    EmailDeliveryStatus,
    EmailLog,
    EmailType,
    Invoice,
    InvoiceStatus,
    Quotation,
    QuotationStatus,
)
from app.modules.commercial.router import get_email_service
from app.main import app

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
FAKE_SECRET_PASSWORD = "super-secret-app-password-1234"


def _auth_header_for(user: User) -> dict:
    token = create_access_token(data={"sub": user.id, "role": user.role})
    return {"Authorization": f"Bearer {token}"}


async def _get_founder(db: AsyncSession) -> User:
    res = await db.execute(select(User).where(User.role == UserRole.FOUNDER.value).limit(1))
    return res.scalar_one()


async def _create_customer(db: AsyncSession) -> User:
    user = User(
        email="customer@example.com",
        password_hash=get_password_hash("Pass1234!"),
        full_name="Test Customer",
        role=UserRole.CUSTOMER.value,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_quotation(db: AsyncSession) -> Quotation:
    q = Quotation(
        quotation_number="VC-2026-0001",
        customer_name="Kasun Perera",
        customer_email="kasun@example.com",
        customer_phone="+94771234567",
        status=QuotationStatus.CONFIRMED.value,
        subtotal_lkr=Decimal("4500.00"),
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=Decimal("4500.00"),
        estimated_amount_lkr=Decimal("4500.00"),
        final_amount_lkr=Decimal("4500.00"),
        valid_until=datetime.now(timezone.utc) + timedelta(days=14),
    )
    db.add(q)
    await db.flush()
    return q


async def _create_invoice(db: AsyncSession, quote: Quotation | None = None) -> Invoice:
    inv = Invoice(
        invoice_number="INV-2026-0001",
        quotation_id=quote.id if quote else None,
        customer_name="Kasun Perera",
        customer_email="kasun@example.com",
        customer_phone="+94771234567",
        subtotal_lkr=Decimal("4500.00"),
        discount_lkr=Decimal("0.00"),
        total_amount_lkr=Decimal("4500.00"),
        status=InvoiceStatus.ISSUED.value,
        due_date=datetime.now(timezone.utc) + timedelta(days=14),
    )
    db.add(inv)
    await db.flush()
    return inv


def _make_smtp_mock():
    server = MagicMock()
    server.send_message.return_value = {}
    cm = MagicMock()
    cm.__enter__.return_value = server
    cm.__exit__.return_value = False
    return cm, server


@pytest.mark.asyncio
async def test_send_quotation_email_success(async_client: AsyncClient, db_session: AsyncSession):
    """1. Successful quotation email with PDF attachment via Gmail STARTTLS."""
    founder = await _get_founder(db_session)
    quote = await _create_quotation(db_session)
    await db_session.commit()

    provider = GmailSMTPProvider(
        host="smtp.gmail.com",
        port=587,
        username="vcgraphicsofficial@gmail.com",
        password=FAKE_SECRET_PASSWORD,
        from_name="Vision Craft",
    )
    app.dependency_overrides[get_email_service] = lambda: EmailService(provider=provider)
    cm, server = _make_smtp_mock()

    try:
        with patch("app.core.email.smtp_provider.smtplib.SMTP", return_value=cm) as smtp_cls:
            res = await async_client.post(
                f"/api/v1/commercial/quotations/{quote.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com", "force_resend": "false"},
                files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
    finally:
        app.dependency_overrides.pop(get_email_service, None)

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["success"] is True
    assert body["log"]["status"] == EmailDeliveryStatus.SENT.value
    assert body["log"]["email_type"] == EmailType.QUOTATION.value
    assert body["log"]["subject"] == "Vision Craft | Quotation #VC-2026-0001 (Do Not Reply)"
    assert body["log"]["recipient_email"] == "kasun@example.com"

    smtp_cls.assert_called_once_with("smtp.gmail.com", 587, timeout=20)
    server.starttls.assert_called_once()
    server.login.assert_called_once_with("vcgraphicsofficial@gmail.com", FAKE_SECRET_PASSWORD)
    server.send_message.assert_called_once()

    sent_mime = server.send_message.call_args[0][0]
    assert sent_mime["Subject"] == "Vision Craft | Quotation #VC-2026-0001 (Do Not Reply)"
    assert sent_mime["To"] == "kasun@example.com"
    assert "Vision Craft" in sent_mime["From"]
    assert sent_mime["Reply-To"] == "vcgraphicsofficial@gmail.com"
    attachments = list(sent_mime.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "VC-2026-0001.pdf"
    assert attachments[0].get_payload(decode=True) == SAMPLE_PDF


@pytest.mark.asyncio
async def test_send_invoice_email_success_and_no_auto_send(
    async_client: AsyncClient, db_session: AsyncSession
):
    """2. Successful invoice email with PDF attachment, and generating invoice never auto-sends."""
    founder = await _get_founder(db_session)
    quote = await _create_quotation(db_session)
    await db_session.commit()

    # Generating an invoice must NOT send any email automatically
    with patch("app.core.email.smtp_provider.smtplib.SMTP") as smtp_cls_gen:
        gen_res = await async_client.post(
            f"/api/v1/commercial/quotations/{quote.id}/generate-invoice",
            headers=_auth_header_for(founder),
            json={"due_days": 14},
        )
    assert gen_res.status_code == 201, gen_res.text
    smtp_cls_gen.assert_not_called()
    invoice_id = gen_res.json()["id"]
    invoice_number = gen_res.json()["invoice_number"]

    provider = GmailSMTPProvider(
        host="smtp.gmail.com",
        port=587,
        username="vcgraphicsofficial@gmail.com",
        password=FAKE_SECRET_PASSWORD,
        from_name="Vision Craft",
    )
    app.dependency_overrides[get_email_service] = lambda: EmailService(provider=provider)
    cm, server = _make_smtp_mock()

    try:
        with patch("app.core.email.smtp_provider.smtplib.SMTP", return_value=cm):
            res = await async_client.post(
                f"/api/v1/commercial/invoices/{invoice_id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com", "force_resend": "false"},
                files={"pdf_file": (f"{invoice_number}.pdf", SAMPLE_PDF, "application/pdf")},
            )
    finally:
        app.dependency_overrides.pop(get_email_service, None)

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["success"] is True
    assert body["log"]["email_type"] == EmailType.INVOICE.value
    assert body["log"]["subject"] == f"Vision Craft | Invoice #{invoice_number} (Do Not Reply)"
    assert body["log"]["status"] == EmailDeliveryStatus.SENT.value
    sent_mime = server.send_message.call_args[0][0]
    attachments = list(sent_mime.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == f"{invoice_number}.pdf"
    assert attachments[0].get_payload(decode=True) == SAMPLE_PDF


@pytest.mark.asyncio
async def test_invalid_recipient_email_rejected(async_client: AsyncClient, db_session: AsyncSession):
    """3. Invalid recipient email is rejected without invoking SMTP."""
    founder = await _get_founder(db_session)
    quote = await _create_quotation(db_session)
    await db_session.commit()

    with patch("app.core.email.smtp_provider.smtplib.SMTP") as smtp_cls:
        res = await async_client.post(
            f"/api/v1/commercial/quotations/{quote.id}/send-email",
            headers=_auth_header_for(founder),
            data={"recipient_email": "not-a-valid-email"},
            files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
        )
    assert res.status_code == 400
    smtp_cls.assert_not_called()


@pytest.mark.asyncio
async def test_smtp_authentication_failure_sanitized(
    async_client: AsyncClient, db_session: AsyncSession
):
    """4. SMTP authentication failure logs FAILED and never exposes password."""
    founder = await _get_founder(db_session)
    quote = await _create_quotation(db_session)
    await db_session.commit()

    provider = GmailSMTPProvider(
        host="smtp.gmail.com",
        port=587,
        username="vcgraphicsofficial@gmail.com",
        password=FAKE_SECRET_PASSWORD,
    )
    app.dependency_overrides[get_email_service] = lambda: EmailService(provider=provider)
    cm, server = _make_smtp_mock()
    server.login.side_effect = smtplib.SMTPAuthenticationError(
        535, b"5.7.8 Username and Password not accepted " + FAKE_SECRET_PASSWORD.encode()
    )

    try:
        with patch("app.core.email.smtp_provider.smtplib.SMTP", return_value=cm):
            res = await async_client.post(
                f"/api/v1/commercial/quotations/{quote.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com"},
                files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
    finally:
        app.dependency_overrides.pop(get_email_service, None)

    assert res.status_code == 502
    assert FAKE_SECRET_PASSWORD not in res.text

    logs_res = await async_client.get(
        f"/api/v1/commercial/quotations/{quote.id}/email-logs",
        headers=_auth_header_for(founder),
    )
    assert logs_res.status_code == 200
    logs = logs_res.json()
    assert len(logs) == 1
    assert logs[0]["status"] == EmailDeliveryStatus.FAILED.value
    assert FAKE_SECRET_PASSWORD not in (logs[0]["error_message"] or "")


@pytest.mark.asyncio
async def test_missing_or_invalid_pdf_rejected(async_client: AsyncClient, db_session: AsyncSession):
    """5. Missing or non-PDF attachment is rejected with 400."""
    founder = await _get_founder(db_session)
    inv = await _create_invoice(db_session)
    await db_session.commit()

    # Missing file
    res_missing = await async_client.post(
        f"/api/v1/commercial/invoices/{inv.id}/send-email",
        headers=_auth_header_for(founder),
        data={"recipient_email": "kasun@example.com"},
    )
    assert res_missing.status_code == 400

    # Non-PDF bytes
    res_invalid = await async_client.post(
        f"/api/v1/commercial/invoices/{inv.id}/send-email",
        headers=_auth_header_for(founder),
        data={"recipient_email": "kasun@example.com"},
        files={"pdf_file": ("fake.pdf", b"not a pdf at all", "application/pdf")},
    )
    assert res_invalid.status_code == 400


@pytest.mark.asyncio
async def test_network_failure_logs_failed(async_client: AsyncClient, db_session: AsyncSession):
    """6. Network failure during SMTP connect records FAILED and returns 502."""
    founder = await _get_founder(db_session)
    inv = await _create_invoice(db_session)
    await db_session.commit()

    provider = GmailSMTPProvider(
        host="smtp.gmail.com",
        port=587,
        username="vcgraphicsofficial@gmail.com",
        password=FAKE_SECRET_PASSWORD,
    )
    app.dependency_overrides[get_email_service] = lambda: EmailService(provider=provider)

    try:
        with patch(
            "app.core.email.smtp_provider.smtplib.SMTP",
            side_effect=OSError("Network is unreachable"),
        ):
            res = await async_client.post(
                f"/api/v1/commercial/invoices/{inv.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com"},
                files={"pdf_file": ("INV-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
    finally:
        app.dependency_overrides.pop(get_email_service, None)

    assert res.status_code == 502
    assert "network error" in res.json()["detail"].lower()

    logs_res = await async_client.get(
        f"/api/v1/commercial/invoices/{inv.id}/email-logs",
        headers=_auth_header_for(founder),
    )
    assert logs_res.status_code == 200
    assert len(logs_res.json()) == 1
    assert logs_res.json()[0]["status"] == EmailDeliveryStatus.FAILED.value


@pytest.mark.asyncio
async def test_resend_duplicate_safeguard_and_explicit_resend(
    async_client: AsyncClient, db_session: AsyncSession
):
    """7. Duplicate send is blocked (409) unless force_resend=true; quotation count unchanged."""
    founder = await _get_founder(db_session)
    quote = await _create_quotation(db_session)
    await db_session.commit()

    provider = GmailSMTPProvider(
        host="smtp.gmail.com",
        port=587,
        username="vcgraphicsofficial@gmail.com",
        password=FAKE_SECRET_PASSWORD,
    )
    app.dependency_overrides[get_email_service] = lambda: EmailService(provider=provider)
    cm, _ = _make_smtp_mock()

    try:
        with patch("app.core.email.smtp_provider.smtplib.SMTP", return_value=cm):
            first = await async_client.post(
                f"/api/v1/commercial/quotations/{quote.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com", "force_resend": "false"},
                files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
            assert first.status_code == 200

            dup = await async_client.post(
                f"/api/v1/commercial/quotations/{quote.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com", "force_resend": "false"},
                files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
            assert dup.status_code == 409

            resend = await async_client.post(
                f"/api/v1/commercial/quotations/{quote.id}/send-email",
                headers=_auth_header_for(founder),
                data={"recipient_email": "kasun@example.com", "force_resend": "true"},
                files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
            )
            assert resend.status_code == 200
    finally:
        app.dependency_overrides.pop(get_email_service, None)

    q_count = (await db_session.execute(select(Quotation))).scalars().all()
    assert len(q_count) == 1

    logs = (
        await db_session.execute(
            select(EmailLog).where(EmailLog.quotation_id == quote.id)
        )
    ).scalars().all()
    assert len(logs) == 2
    assert all(l.status == EmailDeliveryStatus.SENT.value for l in logs)


@pytest.mark.asyncio
async def test_unauthorized_users_cannot_send_email(
    async_client: AsyncClient, db_session: AsyncSession
):
    """8. Unauthenticated (401) and non-admin customer (403) cannot send emails or view logs."""
    customer = await _create_customer(db_session)
    quote = await _create_quotation(db_session)
    inv = await _create_invoice(db_session, quote)
    await db_session.commit()

    # Unauthenticated
    unauth_q = await async_client.post(
        f"/api/v1/commercial/quotations/{quote.id}/send-email",
        data={"recipient_email": "kasun@example.com"},
        files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
    )
    assert unauth_q.status_code == 401

    # Customer role forbidden
    cust_q = await async_client.post(
        f"/api/v1/commercial/quotations/{quote.id}/send-email",
        headers=_auth_header_for(customer),
        data={"recipient_email": "kasun@example.com"},
        files={"pdf_file": ("VC-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
    )
    assert cust_q.status_code == 403

    cust_inv = await async_client.post(
        f"/api/v1/commercial/invoices/{inv.id}/send-email",
        headers=_auth_header_for(customer),
        data={"recipient_email": "kasun@example.com"},
        files={"pdf_file": ("INV-2026-0001.pdf", SAMPLE_PDF, "application/pdf")},
    )
    assert cust_inv.status_code == 403

    cust_logs = await async_client.get(
        f"/api/v1/commercial/quotations/{quote.id}/email-logs",
        headers=_auth_header_for(customer),
    )
    assert cust_logs.status_code == 403


def test_unconfigured_provider_raises_configuration_error():
    """Verify missing SMTP credentials raises EmailConfigurationError cleanly."""
    provider = GmailSMTPProvider(username=None, password=None)
    assert provider.is_configured is False
    with pytest.raises(EmailConfigurationError):
        provider.send(
            EmailMessageData(
                to_email="kasun@example.com",
                subject="Test",
                html_body="<p>Hi</p>",
                text_body="Hi",
            )
        )
