"""Email Service Package."""
from app.core.email.base import (
    EmailAttachment,
    EmailConfigurationError,
    EmailDeliveryError,
    EmailMessageData,
    EmailProvider,
    validate_email_address,
)
from app.core.email.smtp_provider import GmailSMTPProvider
from app.core.email.service import EmailService, get_default_email_provider

__all__ = [
    "EmailAttachment",
    "EmailConfigurationError",
    "EmailDeliveryError",
    "EmailMessageData",
    "EmailProvider",
    "EmailService",
    "GmailSMTPProvider",
    "get_default_email_provider",
    "validate_email_address",
]
