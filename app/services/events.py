import json
from datetime import timedelta
from functools import lru_cache
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import SessionLocal, iso, utcnow
from app.models import Activity, OutboxEvent

def emit(db: Session, event_type: str, aggregate_id: str, payload: dict) -> None:
    # Call in the same transaction as the business change. Payloads must contain no PII or credentials.
    db.add(OutboxEvent(event_type=event_type, aggregate_id=aggregate_id,
                       payload=json.dumps(payload, separators=(',', ':'))))

def kafka_options() -> dict:
    s = get_settings()
    result = {'bootstrap_servers': s.kafka_bootstrap_servers.split(','),
              'security_protocol': s.kafka_security_protocol}
    if s.kafka_security_protocol.startswith('SASL'):
        result.update(sasl_mechanism=s.kafka_sasl_mechanism,
                      sasl_plain_username=s.kafka_sasl_username,
                      sasl_plain_password=s.kafka_sasl_password)
    return result

@lru_cache
def producer():
    from kafka import KafkaProducer
    return KafkaProducer(**kafka_options(), acks='all', retries=3, max_block_ms=5000,
                         request_timeout_ms=5000, api_version_auto_timeout_ms=5000,
                         value_serializer=lambda v: json.dumps(v).encode())

def apply_event(db: Session, message: dict) -> bool:
    if db.get(Activity, message['id']):
        return False
    db.add(Activity(event_id=message['id'], event_type=message['type'],
                    aggregate_id=message['aggregate_id'], payload=json.dumps(message['payload'])))
    return True

def dispatch_events(batch: int = 30) -> int:
    sent = 0
    for _ in range(batch):
        with SessionLocal() as db, db.begin():
            item = db.scalar(select(OutboxEvent).where(OutboxEvent.published_at.is_(None),
                            OutboxEvent.next_attempt_at <= utcnow())
                            .order_by(OutboxEvent.created_at).with_for_update(skip_locked=True).limit(1))
            if not item:
                break
            message = {'schema_version': 1, 'id': item.id, 'type': item.event_type,
                       'aggregate_id': item.aggregate_id, 'occurred_at': iso(item.created_at),
                       'payload': json.loads(item.payload)}
            try:
                if get_settings().event_bus == 'kafka':
                    producer().send(get_settings().kafka_topic, key=item.aggregate_id.encode(), value=message).get(timeout=8)
                else:
                    apply_event(db, message)
                item.published_at = utcnow()
                item.last_error = ''
                sent += 1
            except Exception as exc:
                item.attempts += 1
                item.next_attempt_at = utcnow() + timedelta(seconds=min(300, 2 ** min(item.attempts, 8)))
                item.last_error = type(exc).__name__[:120]
    return sent
