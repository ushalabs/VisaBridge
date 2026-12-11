"""Email outbox. Messages contain no sensitive case data (links + generic text only)."""
import smtplib
import uuid
from email.message import EmailMessage as MimeMessage

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.jobs.models import EmailMessage
from app.jobs.queue import enqueue, handler

TEMPLATES = {
    "verify_email": ("Verify your VisaBridge email",
                     "Confirm your email address to finish creating your account:\n{link}\n\n"
                     "The link expires in 24 hours. If you did not sign up, ignore this message."),
    "password_reset": ("Reset your VisaBridge password",
                       "A password reset was requested for your account:\n{link}\n\n"
                       "The link expires in 1 hour. If you did not request this, you can ignore it."),
    "case_invitation": ("You have been invited to a VisaBridge case",
                        "Someone invited you to collaborate on a case in VisaBridge.\n"
                        "Accept the invitation:\n{link}\n\nThe invitation expires in 7 days."),
    "notification": ("You have a new VisaBridge notification",
                     "There is an update in your VisaBridge account. Sign in to view it:\n{link}"),
}


def send_template(db: Session, to: str, template: str, **params) -> EmailMessage:
    subject, body = TEMPLATES[template]
    msg = EmailMessage(id=uuid.uuid4(), to_address=to.lower(), subject=subject, body_text=body.format(**params),
                       template=template, status="queued", created_at=utcnow())
    db.add(msg)
    db.flush()
    enqueue(db, "email.deliver", {"message_id": str(msg.id)}, dedupe_key=f"email:{msg.id}")
    return msg


@handler("email.deliver")
def deliver(db: Session, payload: dict) -> None:
    msg = db.get(EmailMessage, uuid.UUID(payload["message_id"]))
    if msg is None or msg.status == "sent":
        return
    s = get_settings()
    if s.smtp_host:
        mime = MimeMessage()
        mime["From"], mime["To"], mime["Subject"] = s.mail_from, msg.to_address, msg.subject
        mime.set_content(msg.body_text)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.send_message(mime)
        msg.status = "sent"
    else:
        msg.status = "captured"  # local sink only; no provider configured
    msg.sent_at = utcnow()
