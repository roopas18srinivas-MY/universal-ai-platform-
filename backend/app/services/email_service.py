"""Sends room invitation emails through an SMTP account set in .env (optional)."""

import smtplib
from email.message import EmailMessage

from app.core.config import settings


def _password() -> str:
    pw = settings.smtp_password
    return pw.get_secret_value().replace(" ", "").strip() if pw else ""


def is_configured() -> bool:
    return bool(settings.smtp_user.strip() and _password())


def send_email(to: str, subject: str, body: str) -> str | None:
    """Returns None when the mail server accepted the message, else a readable error."""
    if not is_configured():
        return "email is not set up on the server"
    msg = EmailMessage()
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_user}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            server.starttls()
        with server:
            server.login(settings.smtp_user, _password())
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        return "the email account rejected the login"
    except (smtplib.SMTPException, OSError) as exc:
        return "the mail server failed: " + str(exc)
    return None


def send_invite(to: str, inviter: str, room_name: str, link: str) -> str | None:
    base = settings.frontend_url.rstrip("/")
    body = "\n".join([
        "Hi,",
        "",
        f'{inviter} invited you to join the discussion room "{room_name}" on Campus Connect.',
        "",
        "Open this link to join (log in first):",
        link,
        "",
        f"No account yet? Register with this email address first: {base}/register.html",
    ])
    return send_email(to, f'{inviter} invited you to "{room_name}" on Campus Connect', body)