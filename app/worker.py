"""Run as `python -m app.worker`, or in the API for a small single-process demo."""
import logging
import signal
import threading
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import delete, select
from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import LoginSession, MailJob, OneTimeToken, Order, Settlement
from app.services.events import dispatch_events, emit
from app.services.mail import dispatch_mail
from app.services.trading import match_order

log = logging.getLogger(__name__)

def match_limits() -> int:
    with SessionLocal() as db:
        pending = db.execute(select(Order.user_id, Order.id).where(Order.status == 'OPEN').order_by(Order.created_at)).all()
    fills = 0
    for user_id, order_id in pending:
        try:
            with SessionLocal() as db, db.begin():
                fills += int(match_order(db, user_id, order_id))
        except HTTPException:
            continue  # Failed/stale feed or an order changed concurrently; no made-up fallback fill.
        except Exception as exc:
            log.warning('Limit matcher failed: %s', type(exc).__name__)
    return fills

def settle_due() -> None:
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    with SessionLocal() as db, db.begin():
        for row in db.scalars(select(Settlement).where(Settlement.status == 'PENDING_SIMULATED',
                             Settlement.due_date <= today).with_for_update(skip_locked=True).limit(200)):
            row.status = 'SETTLED_SIMULATED'
            emit(db, 'settlement.marked_simulated', row.id, {'order_id': row.order_id, 'user_id': row.user_id})

def cleanup() -> None:
    now = utcnow()
    with SessionLocal() as db, db.begin():
        db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
        db.execute(delete(OneTimeToken).where(OneTimeToken.expires_at < now - timedelta(days=7)))
        # Unsent encrypted secrets also expire; administrators must issue new links.
        for row in db.scalars(select(MailJob).where(MailJob.body_ciphertext.is_not(None),
                            MailJob.created_at < now - timedelta(days=3)).with_for_update(skip_locked=True)):
            row.body_ciphertext, row.status, row.last_error = None, 'EXPIRED', 'Link lifetime exceeded'

def tick() -> None:
    # Independent commits prevent a Kafka outage from rolling back a completed order.
    for function in (match_limits, settle_due, dispatch_mail, dispatch_events):
        try:
            function()
        except Exception as exc:
            log.warning('%s failed: %s', function.__name__, type(exc).__name__)

def run(stop: threading.Event) -> None:
    counter = 0
    while not stop.is_set():
        tick()
        counter += 1
        if counter % 120 == 0:
            try:
                cleanup()
            except Exception as exc:
                log.warning('Cleanup failed: %s', type(exc).__name__)
        stop.wait(get_settings().worker_interval_seconds)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    run(stop)
