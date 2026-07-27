import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger("nexus.notifications")


def send_email(to: str, subject: str, body: str) -> None:
    if not settings.SMTP_HOST:
        logger.info("SMTP not configured — dry run. To=%s Subject=%s\n%s", to, subject, body)
        return

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
        if settings.SMTP_TLS:
            server.starttls()
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(message)


def send_invitation_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/invite/{token}"
    send_email(to, "You've been invited to Nexus", f"You've been invited to Nexus. Accept your invite: {link}")


def send_password_reset_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password/{token}"
    send_email(to, "Reset your Nexus password", f"Reset your password: {link}\n\nIf you didn't request this, ignore this email.")
