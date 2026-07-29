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


def send_approval_requested_email(to: str, document_title: str, document_id, requested_by: str) -> None:
    link = f"{settings.FRONTEND_URL}/documents/{document_id}"
    send_email(
        to,
        f'Approval requested: "{document_title}"',
        f'{requested_by} requested your approval on "{document_title}". Review it here: {link}',
    )


def send_approval_decided_email(to: str, document_title: str, document_id, decision: str, approver: str, comment: str | None) -> None:
    link = f"{settings.FRONTEND_URL}/documents/{document_id}"
    note = f"\n\nComment: {comment}" if comment else ""
    send_email(
        to,
        f'"{document_title}" was {decision}',
        f'{approver} {decision} "{document_title}". View it here: {link}{note}',
    )


def send_subscription_email(to: str, subject: str, body: str) -> None:
    send_email(to, subject, body)


def send_thread_mention_email(to: str, thread_title: str, thread_id, mentioned_by: str) -> None:
    link = f"{settings.FRONTEND_URL}/threads/{thread_id}"
    send_email(
        to,
        f'You were mentioned in "{thread_title}"',
        f'{mentioned_by} mentioned you in "{thread_title}". View it here: {link}',
    )
