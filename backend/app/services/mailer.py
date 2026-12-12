"""Outgoing email. Without SMTP settings, messages are written to the API log instead (development)."""
import logging
import smtplib
from email.message import EmailMessage

from ..config import get_settings

log = logging.getLogger("arenahub.mail")


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        log.warning("Email not sent (no ARENAHUB_SMTP_HOST configured).\nTo: %s\nSubject: %s\n\n%s", to, subject, body)
        if s.mail_outbox:
            with open(s.mail_outbox, "a", encoding="utf-8") as outbox:
                outbox.write(f"To: {to}\nSubject: {subject}\n\n{body}\n\n----\n")
        return
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        log.exception("Sending email to %s failed", to)


def send_password_reset(to: str, name: str, link: str, minutes: int) -> None:
    send_email(
        to,
        "Reset your ArenaHub password",
        f"Hi {name},\n\n"
        f"Someone asked to reset the password for your ArenaHub account. To choose a new one, open:\n\n"
        f"{link}\n\n"
        f"The link works once and expires in {minutes} minutes. If you didn't ask for this, ignore this "
        f"email; your password stays the same.\n\n— ArenaHub",
    )
