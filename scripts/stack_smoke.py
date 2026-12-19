"""Run INSIDE the api container after the full compose stack is healthy.
Tests PostgreSQL persistence, Redis, SMTP delivery and Kafka -> consumer projection.
It creates only dummy integration events and one harmless local test email.
"""
import time
from uuid import uuid4
import httpx
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.models import Activity, MailJob, OutboxEvent
from app.rate_limit import redis_client
from app.services.events import emit
from app.services.mail import queue_mail

settings=get_settings()
if settings.app_env!='development' or settings.smtp_host!='mailpit' or settings.event_bus!='kafka':
    raise SystemExit('This smoke test is restricted to the local full-stack demo configuration.')
assert httpx.get('http://localhost:8000/health/ready',timeout=10).status_code==200
cache=redis_client()
marker=str(uuid4())
cache.setex('gmt:smoke:'+marker,30,'ok')
assert cache.get('gmt:smoke:'+marker)=='ok'
with SessionLocal() as db,db.begin():
    emit(db,'integration.smoke',marker,{'mode':'TEST_ONLY'})
    queue_mail(db,'stack-smoke@example.com','Growmoretrading stack smoke '+marker,'This is a local integration smoke test. No credentials or identity data.')
    db.flush()
    event_id=db.scalar(select(OutboxEvent.id).where(OutboxEvent.aggregate_id==marker))
    mail_id=db.scalar(select(MailJob.id).where(MailJob.subject=='Growmoretrading stack smoke '+marker))
for _ in range(45):
    with SessionLocal() as db:
        event=db.get(Activity,event_id)
        job=db.get(MailJob,mail_id)
        if event and job.status=='SENT':
            print('PASS: HTTP, PostgreSQL, Redis, SMTP queue delivery, Kafka publication and consumer projection.')
            break
    time.sleep(2)
else:
    raise SystemExit('Smoke check failed. Inspect worker and consumer logs and the administrator delivery panels.')
