"""Reusable branded HTML and plain-text email templates for Vision Craft."""
from decimal import Decimal
import html
from typing import Optional, Tuple

BRAND_EMAIL = "vcgraphicsofficial@gmail.com"
BRAND_PHONE = "+94 75 433 9117 / +94 75 258 5027"
BRAND_WEBSITE = "https://visioncraft.web.lk"
BRAND_ADDRESS = "Wadduwa • Rathmalana • Galle, Sri Lanka"


def _format_lkr(amount: Decimal) -> str:
    return f"LKR {amount:,.2f}"


def _wrap_html_layout(title: str, badge: str, accent_color: str, body_html: str) -> str:
    escaped_title = html.escape(title)
    escaped_badge = html.escape(badge)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escaped_title}</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;">
          <tr>
            <td style="background-color:#0f172a;padding:24px 28px;border-bottom:3px solid {accent_color};">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td>
                    <span style="font-size:22px;font-weight:800;color:#ffffff;letter-spacing:-0.3px;">Vision <span style="color:#3b82f6;">Craft</span></span>
                    <div style="font-size:11px;color:#94a3b8;margin-top:4px;">3D Printing, PCB Design &amp; Engineering Projects | Sri Lanka</div>
                  </td>
                  <td align="right" valign="middle">
                    <span style="display:inline-block;background-color:{accent_color};color:#ffffff;font-size:11px;font-weight:700;padding:5px 10px;border-radius:6px;letter-spacing:0.5px;">{escaped_badge}</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;font-size:14px;line-height:1.6;color:#334155;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e2e8f0;padding:20px 28px;font-size:12px;color:#475569;line-height:1.6;">
              <strong style="color:#0f172a;">Vision Craft</strong><br />
              {html.escape(BRAND_ADDRESS)}<br />
              Phone / WhatsApp: <a href="https://wa.me/94754339117" style="color:#2563eb;text-decoration:none;">{html.escape(BRAND_PHONE)}</a><br />
              Email: <a href="mailto:{BRAND_EMAIL}" style="color:#2563eb;text-decoration:none;">{BRAND_EMAIL}</a><br />
              Website: <a href="{BRAND_WEBSITE}" style="color:#2563eb;text-decoration:none;">{BRAND_WEBSITE}</a>
              <div style="margin-top:12px;padding:10px 12px;background-color:#fef2f2;border:1px solid #fecaca;border-radius:6px;font-size:11px;color:#991b1b;">
                <strong>Do not reply to this email.</strong> This is an automated message. Please send all replies and enquiries to <a href="mailto:{BRAND_EMAIL}" style="color:#991b1b;font-weight:700;text-decoration:underline;">{BRAND_EMAIL}</a>.
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_quotation_email(
    customer_name: str,
    quotation_number: str,
    total_amount_lkr: Optional[Decimal] = None,
    valid_until_str: Optional[str] = None,
) -> Tuple[str, str, str]:
    """Return (subject, html_body, text_body) for a quotation email."""
    safe_name = html.escape(customer_name.strip() or "Valued Customer")
    safe_ref = html.escape(quotation_number)
    subject = f"Vision Craft | Quotation #{quotation_number} (Do Not Reply)"

    summary_rows = f"""
      <tr>
        <td style="padding:8px 12px;color:#64748b;font-size:12px;border-bottom:1px solid #e2e8f0;">Quotation Reference</td>
        <td style="padding:8px 12px;color:#0f172a;font-size:13px;font-weight:700;border-bottom:1px solid #e2e8f0;text-align:right;font-family:monospace;">{safe_ref}</td>
      </tr>"""
    if total_amount_lkr is not None and total_amount_lkr > Decimal("0.00"):
        summary_rows += f"""
      <tr>
        <td style="padding:8px 12px;color:#64748b;font-size:12px;border-bottom:1px solid #e2e8f0;">Quoted Total</td>
        <td style="padding:8px 12px;color:#0f172a;font-size:13px;font-weight:700;border-bottom:1px solid #e2e8f0;text-align:right;font-family:monospace;">{html.escape(_format_lkr(total_amount_lkr))}</td>
      </tr>"""
    if valid_until_str:
        summary_rows += f"""
      <tr>
        <td style="padding:8px 12px;color:#64748b;font-size:12px;">Valid Until</td>
        <td style="padding:8px 12px;color:#0f172a;font-size:13px;font-weight:600;text-align:right;">{html.escape(valid_until_str)}</td>
      </tr>"""

    body_html = f"""
      <p style="margin:0 0 14px 0;color:#0f172a;font-size:15px;">Hello <strong>{safe_name}</strong>,</p>
      <p style="margin:0 0 14px 0;">Thank you for choosing <strong>Vision Craft</strong>. Please find your official quotation <strong>#{safe_ref}</strong> attached to this email as a PDF document.</p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin:18px 0;">
        {summary_rows}
      </table>
      <p style="margin:0 0 14px 0;">Kindly review the attached quotation and contact us at <a href="mailto:{BRAND_EMAIL}" style="color:#2563eb;text-decoration:none;font-weight:600;">{BRAND_EMAIL}</a> or on WhatsApp to confirm so we can proceed with your order and issue your invoice.</p>
      <p style="margin:18px 0 0 0;">Best regards,<br /><strong style="color:#0f172a;">The Vision Craft Team</strong></p>
    """

    html_body = _wrap_html_layout(subject, "QUOTATION", "#2563eb", body_html)

    text_lines = [
        f"Hello {customer_name.strip() or 'Valued Customer'},",
        "",
        "Thank you for choosing Vision Craft.",
        f"Please find your official quotation #{quotation_number} attached as a PDF document.",
        "",
        f"Quotation Reference: {quotation_number}",
    ]
    if total_amount_lkr is not None and total_amount_lkr > Decimal("0.00"):
        text_lines.append(f"Quoted Total: {_format_lkr(total_amount_lkr)}")
    if valid_until_str:
        text_lines.append(f"Valid Until: {valid_until_str}")
    text_lines.extend([
        "",
        f"Please review the attached quotation and contact us at {BRAND_EMAIL} or message us on WhatsApp to confirm so we can proceed with your order and issue your invoice.",
        "",
        "Best regards,",
        "The Vision Craft Team",
        f"Phone / WhatsApp: {BRAND_PHONE}",
        f"Email: {BRAND_EMAIL}",
        f"Website: {BRAND_WEBSITE}",
        "",
        f"DO NOT REPLY TO THIS EMAIL. Please send all replies and enquiries to {BRAND_EMAIL}.",
    ])
    return subject, html_body, "\n".join(text_lines)


def render_invoice_email(
    customer_name: str,
    invoice_number: str,
    total_amount_lkr: Optional[Decimal] = None,
    due_date_str: Optional[str] = None,
) -> Tuple[str, str, str]:
    """Return (subject, html_body, text_body) for an invoice email."""
    safe_name = html.escape(customer_name.strip() or "Valued Customer")
    safe_ref = html.escape(invoice_number)
    subject = f"Vision Craft | Invoice #{invoice_number} (Do Not Reply)"

    summary_rows = f"""
      <tr>
        <td style="padding:8px 12px;color:#64748b;font-size:12px;border-bottom:1px solid #e2e8f0;">Invoice Number</td>
        <td style="padding:8px 12px;color:#0f172a;font-size:13px;font-weight:700;border-bottom:1px solid #e2e8f0;text-align:right;font-family:monospace;">{safe_ref}</td>
      </tr>"""
    if total_amount_lkr is not None and total_amount_lkr > Decimal("0.00"):
        summary_rows += f"""
      <tr>
        <td style="padding:8px 12px;color:#64748b;font-size:12px;">Grand Total</td>
        <td style="padding:8px 12px;color:#0f172a;font-size:13px;font-weight:700;text-align:right;font-family:monospace;">{html.escape(_format_lkr(total_amount_lkr))}</td>
      </tr>"""

    body_html = f"""
      <p style="margin:0 0 14px 0;color:#0f172a;font-size:15px;">Hello <strong>{safe_name}</strong>,</p>
      <p style="margin:0 0 14px 0;">Thank you for your business with <strong>Vision Craft</strong>. Please find your official invoice <strong>#{safe_ref}</strong> attached to this email as a PDF document.</p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin:18px 0;">
        {summary_rows}
      </table>
      <div style="background-color:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;padding:12px 14px;margin:16px 0;font-size:12px;color:#065f46;">
        <strong style="display:block;margin-bottom:4px;">Bank Transfer Details</strong>
        Account Name: M. T. N. Karunarathna<br />
        Account Number: 8026444440 (LKR)<br />
        Bank: Commercial Bank &ndash; Wadduwa (Branch Code: 146)
      </div>
      <p style="margin:0 0 14px 0;">If you have any questions about this invoice or need to share your payment slip, please contact us at <a href="mailto:{BRAND_EMAIL}" style="color:#2563eb;text-decoration:none;font-weight:600;">{BRAND_EMAIL}</a> or on WhatsApp.</p>
      <p style="margin:18px 0 0 0;">Best regards,<br /><strong style="color:#0f172a;">The Vision Craft Team</strong></p>
    """

    html_body = _wrap_html_layout(subject, "INVOICE", "#059669", body_html)

    text_lines = [
        f"Hello {customer_name.strip() or 'Valued Customer'},",
        "",
        "Thank you for your business with Vision Craft.",
        f"Please find your official invoice #{invoice_number} attached as a PDF document.",
        "",
        f"Invoice Number: {invoice_number}",
    ]
    if total_amount_lkr is not None and total_amount_lkr > Decimal("0.00"):
        text_lines.append(f"Grand Total: {_format_lkr(total_amount_lkr)}")
    text_lines.extend([
        "",
        "Bank Transfer Details:",
        "Account Name: M. T. N. Karunarathna",
        "Account Number: 8026444440 (LKR)",
        "Bank: Commercial Bank - Wadduwa (Branch Code: 146)",
        "",
        f"If you have any questions about this invoice or wish to share your payment slip, please contact us at {BRAND_EMAIL} or on WhatsApp.",
        "",
        "Best regards,",
        "The Vision Craft Team",
        f"Phone / WhatsApp: {BRAND_PHONE}",
        f"Email: {BRAND_EMAIL}",
        f"Website: {BRAND_WEBSITE}",
        "",
        f"DO NOT REPLY TO THIS EMAIL. Please send all replies and enquiries to {BRAND_EMAIL}.",
    ])
    return subject, html_body, "\n".join(text_lines)
