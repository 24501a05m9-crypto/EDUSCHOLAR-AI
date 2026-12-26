import html
import logging
import re
import smtplib
from email.message import EmailMessage
from typing import Callable

from app.core.config import settings

logger = logging.getLogger("eduscholar.email")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(email: str | None) -> bool:
    if not email:
        return False
    return bool(_EMAIL_RE.match(email.strip()))


def render_notification_email(
    *,
    title: str,
    message: str,
    recipient_name: str | None = None,
    link_path: str | None = None,
    deadline_label: str | None = None,
) -> tuple[str, str, str]:
    """Return (subject, text_body, html_body) with safe HTML escaping and no secrets."""
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    action_url = (
        link_path
        if link_path and link_path.startswith(("http://", "https://"))
        else f"{base_url}{link_path or '/student/notifications'}"
    )
    prefs_url = f"{base_url}/student/profile"
    greeting = f"Hello {recipient_name.strip()}," if recipient_name else "Hello,"
    subject = f"{settings.APP_NAME}: {title}"

    text_lines = [
        greeting,
        "",
        title,
        message,
    ]
    if deadline_label:
        text_lines.append(f"Deadline: {deadline_label}")
    text_lines.extend(
        [
            "",
            f"View details: {action_url}",
            "",
            "---",
            f"Manage your notification preferences: {prefs_url}",
            f"You are receiving this email from {settings.APP_NAME}.",
        ]
    )
    text_body = "\n".join(text_lines)

    safe_greeting = html.escape(greeting)
    safe_title = html.escape(title)
    safe_message = html.escape(message).replace("\n", "<br />")
    safe_action_url = html.escape(action_url, quote=True)
    safe_prefs_url = html.escape(prefs_url, quote=True)
    safe_app_name = html.escape(settings.APP_NAME)
    deadline_block = (
        f'<p style="margin:12px 0;padding:10px 14px;background:#fffbeb;border:1px solid #fde68a;border-radius:6px;color:#92400e;font-size:14px;">'
        f"<strong>Deadline:</strong> {html.escape(deadline_label)}</p>"
        if deadline_label
        else ""
    )

    html_body = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background:#1e3a8a;padding:20px 24px;color:#ffffff;">
              <strong style="font-size:18px;letter-spacing:0.2px;">{safe_app_name}</strong>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;">
              <p style="margin:0 0 12px;font-size:14px;color:#475569;">{safe_greeting}</p>
              <h1 style="margin:0 0 12px;font-size:20px;color:#0f172a;">{safe_title}</h1>
              <p style="margin:0 0 16px;font-size:15px;line-height:1.55;color:#334155;">{safe_message}</p>
              {deadline_block}
              <p style="margin:20px 0 8px;">
                <a href="{safe_action_url}" style="display:inline-block;padding:11px 20px;background:#1e3a8a;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:600;font-size:14px;">View in {safe_app_name}</a>
              </p>
            </td>
          </tr>
          <tr>
            <td style="background:#f1f5f9;padding:16px 24px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;">
              <p style="margin:0 0 6px;">You can update or unsubscribe from email notifications at any time in your <a href="{safe_prefs_url}" style="color:#1e3a8a;">Notification Preferences</a>.</p>
              <p style="margin:0;">This is an automated message from {safe_app_name}. Do not reply to this email.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return subject, text_body, html_body


def send_via_smtp(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    """Send an email using configured SMTP settings. Raises on failure."""
    if not settings.SMTP_ENABLED:
        raise RuntimeError("SMTP delivery is disabled (SMTP_ENABLED=false)")
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        raise RuntimeError("SMTP_HOST and SMTP_FROM_EMAIL must be configured")

    msg = EmailMessage()
    sender_name = settings.SMTP_FROM_NAME or settings.APP_NAME
    msg["From"] = f"{sender_name} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    if settings.SMTP_USE_SSL:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            if settings.SMTP_USE_TLS:
                server.starttls()
                server.ehlo()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)


EmailSenderFn = Callable[..., None]
_custom_sender: EmailSenderFn | None = None


def set_email_sender(sender: EmailSenderFn | None) -> None:
    """Allow tests to inject a mock email sender without touching SMTP."""
    global _custom_sender
    _custom_sender = sender


def dispatch_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    sender = _custom_sender or send_via_smtp
    sender(
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
