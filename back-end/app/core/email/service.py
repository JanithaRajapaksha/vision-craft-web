"""High-level Email Service orchestrating provider selection and async delivery."""
import asyncio
from decimal import Decimal
from typing import Optional, Tuple
from app.config import settings
from app.core.email.base import (
    EmailAttachment,
    EmailMessageData,
    EmailProvider,
    validate_email_address,
)
from app.core.email.smtp_provider import GmailSMTPProvider
from app.core.email.templates import render_invoice_email, render_quotation_email


def get_default_email_provider() -> EmailProvider:
    """Build the configured email provider (Gmail SMTP)."""
    return GmailSMTPProvider(
        host=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USERNAME,
        password=settings.SMTP_PASSWORD,
        from_name=settings.SMTP_FROM_NAME,
        timeout_seconds=settings.SMTP_TIMEOUT_SECONDS,
    )


class EmailService:
    """Provider-agnostic service for sending quotation and invoice emails."""

    def __init__(self, provider: Optional[EmailProvider] = None) -> None:
        self.provider = provider or get_default_email_provider()

    @property
    def is_configured(self) -> bool:
        return self.provider.is_configured

    async def send_quotation_email(
        self,
        *,
        recipient_email: str,
        customer_name: str,
        quotation_number: str,
        pdf_bytes: bytes,
        total_amount_lkr: Optional[Decimal] = None,
        valid_until_str: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Send a quotation PDF email. Returns (validated_recipient, subject)."""
        validated_to = validate_email_address(recipient_email)
        subject, html_body, text_body = render_quotation_email(
            customer_name=customer_name,
            quotation_number=quotation_number,
            total_amount_lkr=total_amount_lkr,
            valid_until_str=valid_until_str,
        )
        msg = EmailMessageData(
            to_email=validated_to,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            attachments=[
                EmailAttachment(
                    filename=f"{quotation_number}.pdf",
                    content=pdf_bytes,
                    content_type="application/pdf",
                )
            ],
            reply_to=settings.SMTP_REPLY_TO or settings.SMTP_USERNAME or None,
        )
        await asyncio.to_thread(self.provider.send, msg)
        return validated_to, subject

    async def send_invoice_email(
        self,
        *,
        recipient_email: str,
        customer_name: str,
        invoice_number: str,
        pdf_bytes: bytes,
        total_amount_lkr: Optional[Decimal] = None,
        due_date_str: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Send an invoice PDF email. Returns (validated_recipient, subject)."""
        validated_to = validate_email_address(recipient_email)
        subject, html_body, text_body = render_invoice_email(
            customer_name=customer_name,
            invoice_number=invoice_number,
            total_amount_lkr=total_amount_lkr,
            due_date_str=due_date_str,
        )
        msg = EmailMessageData(
            to_email=validated_to,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            attachments=[
                EmailAttachment(
                    filename=f"{invoice_number}.pdf",
                    content=pdf_bytes,
                    content_type="application/pdf",
                )
            ],
            reply_to=settings.SMTP_REPLY_TO or settings.SMTP_USERNAME or None,
        )
        await asyncio.to_thread(self.provider.send, msg)
        return validated_to, subject
