"""Gmail SMTP Email Provider using STARTTLS and a Google App Password."""
from email.message import EmailMessage
from email.utils import formataddr
import smtplib
import socket
import ssl
from typing import Optional
from app.core.logging import logger
from app.core.email.base import (
    EmailConfigurationError,
    EmailDeliveryError,
    EmailMessageData,
    EmailProvider,
    validate_email_address,
)


def _sanitize_error(text: str, secret: Optional[str]) -> str:
    """Strip any accidental credential fragments from error messages."""
    sanitized = (text or "").strip()
    if secret:
        sanitized = sanitized.replace(secret, "***")
        stripped_secret = secret.replace(" ", "")
        if stripped_secret:
            sanitized = sanitized.replace(stripped_secret, "***")
    return sanitized[:500]


class GmailSMTPProvider(EmailProvider):
    """Sends transactional emails through Gmail SMTP using STARTTLS."""

    def __init__(
        self,
        host: str = "smtp.gmail.com",
        port: int = 587,
        username: Optional[str] = None,
        password: Optional[str] = None,
        from_name: str = "Vision Craft",
        timeout_seconds: int = 20,
    ) -> None:
        self.host = (host or "smtp.gmail.com").strip()
        self.port = int(port or 587)
        self.username = username.strip() if username else None
        self.password = password.strip() if password else None
        self.from_name = (from_name or "Vision Craft").strip()
        self.timeout_seconds = int(timeout_seconds or 20)

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.port and self.username and self.password)

    def send(self, message: EmailMessageData) -> None:
        if not self.is_configured:
            raise EmailConfigurationError(
                "Gmail SMTP is not configured. Set SMTP_USERNAME and SMTP_PASSWORD in the server environment."
            )

        recipient = validate_email_address(message.to_email)

        mime = EmailMessage()
        mime["Subject"] = message.subject.replace("\r", " ").replace("\n", " ").strip()
        mime["From"] = formataddr((self.from_name, self.username))
        mime["To"] = recipient
        if message.reply_to:
            mime["Reply-To"] = message.reply_to

        mime.set_content(message.text_body)
        mime.add_alternative(message.html_body, subtype="html")

        for att in message.attachments:
            maintype, _, subtype = att.content_type.partition("/")
            mime.add_attachment(
                att.content,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=att.filename,
            )

        tls_context = ssl.create_default_context()

        try:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout_seconds) as server:
                server.ehlo()
                server.starttls(context=tls_context)
                server.ehlo()
                server.login(self.username, self.password)
                refused = server.send_message(mime)
                if refused:
                    raise EmailDeliveryError(
                        "SMTP server refused the recipient address."
                    )
            logger.info(
                "email_sent_via_smtp",
                host=self.host,
                port=self.port,
                recipient=recipient,
                subject=mime["Subject"],
                attachments=len(message.attachments),
            )
        except smtplib.SMTPAuthenticationError:
            logger.error("smtp_authentication_failed", host=self.host, port=self.port)
            raise EmailDeliveryError(
                "Gmail SMTP authentication failed. Verify SMTP_USERNAME and that SMTP_PASSWORD is a valid Google App Password."
            )
        except smtplib.SMTPRecipientsRefused:
            logger.warning("smtp_recipient_refused", recipient=recipient)
            raise EmailDeliveryError(
                "The recipient email address was rejected by the mail server."
            )
        except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected) as exc:
            detail = _sanitize_error(str(exc), self.password)
            logger.error("smtp_connection_failed", host=self.host, port=self.port, detail=detail)
            raise EmailDeliveryError(
                "Could not connect to the Gmail SMTP server. Please check network connectivity and try again."
            )
        except (socket.timeout, TimeoutError):
            logger.error("smtp_timeout", host=self.host, port=self.port)
            raise EmailDeliveryError(
                "Connection to the Gmail SMTP server timed out. Please try again."
            )
        except OSError as exc:
            detail = _sanitize_error(str(exc), self.password)
            logger.error("smtp_network_error", host=self.host, port=self.port, detail=detail)
            raise EmailDeliveryError(
                "A network error occurred while connecting to the mail server."
            )
        except smtplib.SMTPException as exc:
            detail = _sanitize_error(str(exc), self.password)
            logger.error("smtp_error", detail=detail)
            raise EmailDeliveryError(
                f"Mail server rejected the message: {detail or 'SMTP error.'}"
            )
