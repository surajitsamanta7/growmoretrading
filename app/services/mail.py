"""Durable transactional email queue. Secrets are encrypted, then erased after delivery."""
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import MailJob
from app.security import decrypt, encrypt

# Only used by tests; never enabled in public/local application configuration.
TEST_MAILBOX: list[dict] = []

def queue_mail(db: Session, recipient: str, subject: str, body: str) -> None:
    db.add(MailJob(recipient=recipient, subject=subject, body_ciphertext=encrypt(body)))

def send_mail(item: MailJob) -> None:
    s = get_settings()
    body = decrypt(item.body_ciphertext)
    if s.email_backend == 'memory':
        TEST_MAILBOX.append({'to': item.recipient, 'subject': item.subject, 'body': body})
    elif s.email_backend == 'resend':
        response = httpx.post('https://api.resend.com/emails',
            headers={'Authorization': 'Bearer ' + s.resend_api_key, 'Idempotency-Key': item.id},
            json={'from': s.email_from, 'to': [item.recipient], 'subject': item.subject, 'text': body}, timeout=15)
        response.raise_for_status()
    else:
        message = EmailMessage()
        message['From'], message['To'], message['Subject'] = s.email_from, item.recipient, item.subject
        message['Message-ID'] = f'<{item.id}@growmoretrading.example>'
        message.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(message)

def dispatch_mail(batch: int = 10) -> int:
    sent = 0
    for _ in range(batch):
        with SessionLocal() as db, db.begin():
            item = db.scalar(select(MailJob).where(MailJob.status == 'PENDING', MailJob.next_attempt_at <= utcnow())
                             .order_by(MailJob.created_at).with_for_update(skip_locked=True).limit(1))
            if not item:
                break
            try:
                send_mail(item)
                item.status, item.sent_at, item.last_error = 'SENT', utcnow(), ''
                item.body_ciphertext = None  # Minimize retention of activation secrets.
                sent += 1
            except Exception as exc:
                item.attempts += 1
                item.last_error = type(exc).__name__[:120]  # Never persist provider responses or credentials.
                item.next_attempt_at = utcnow() + timedelta(seconds=min(900, 2 ** item.attempts * 10))
                if item.attempts >= 6:
                    item.status = 'FAILED'
    return sent
