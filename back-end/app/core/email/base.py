"""Modular Email Abstraction & Validation Primitives.

Allows swapping Gmail SMTP for an API provider (e.g., Resend, SES, Postmark)
without rewriting quotation or invoice workflows.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import re
from typing import List, Optional

EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
)


def validate_email_address(email: Optional[str]) -> str:
    """Validate and normalize an email address, raising ValueError if invalid."""
    if not email or not isinstance(email, str):
        raise ValueError("Recipient email address is required.")
    cleaned = email.strip()
    if len(cleaned) > 254 or any(ch in cleaned for ch in ("\r", "\n", " ", "\t")):
        raise ValueError("Invalid recipient email address.")
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid recipient email address format.")
    local, _, domain = cleaned.partition("@")
    if not local or len(local) > 64 or domain.startswith("-") or domain.endswith("-"):
        raise ValueError("Invalid recipient email address.")
    return cleaned


class EmailConfigurationError(Exception):
    """Raised when the email provider is missing required configuration."""


class EmailDeliveryError(Exception):
    """Raised when sending an email fails; message is always sanitized."""


@dataclass(frozen=True)
class EmailAttachment:
    filename: str
    content: bytes
    content_type: str = "application/pdf"


@dataclass(frozen=True)
class EmailMessageData:
    to_email: str
    subject: str
    html_body: str
    text_body: str
    attachments: List[EmailAttachment] = field(default_factory=list)
    reply_to: Optional[str] = None


class EmailProvider(ABC):
    """Abstract base class for pluggable email delivery providers."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the provider has the required configuration to send."""

    @abstractmethod
    def send(self, message: EmailMessageData) -> None:
        """Send an email synchronously. Raise EmailDeliveryError on failure."""
