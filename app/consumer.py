"""Kafka activity projection. Commit offsets only after the database commit.
At-least-once delivery + event-id uniqueness makes duplicate deliveries harmless.
"""
import json
import logging
import time
from sqlalchemy.exc import IntegrityError
from app.config import get_settings
from app.db import SessionLocal
from app.services.events import apply_event, kafka_options

log = logging.getLogger(__name__)

def main() -> None:
    from kafka import KafkaConsumer
    while True:
        consumer = None
        try:
            consumer = KafkaConsumer(get_settings().kafka_topic, **kafka_options(),
                        group_id='growmoretrading-activity-v1', enable_auto_commit=False,
                        auto_offset_reset='earliest', max_poll_records=50,
                        value_deserializer=lambda v: json.loads(v.decode()))
            for message in consumer:
                if message.value.get('schema_version') != 1:
                    raise ValueError('Unsupported event schema; refusing to silently discard an event.')
                try:
                    with SessionLocal() as db, db.begin():
                        apply_event(db, message.value)
                except IntegrityError:
                    # Check that this really was a duplicate, rather than swallowing another DB error.
                    from app.models import Activity
                    with SessionLocal() as db:
                        if not db.get(Activity, message.value['id']):
                            raise
                consumer.commit()
        except KeyboardInterrupt:
            return
        except Exception as exc:
            log.warning('Consumer retry: %s', type(exc).__name__)
            time.sleep(5)
        finally:
            if consumer:
                consumer.close()

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()
