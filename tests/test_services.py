from datetime import timedelta
from uuid import uuid4
import pytest
from sqlalchemy import func, inspect, select
from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import Activity, MailJob, OutboxEvent
from app.services import events, mail
from tests.conftest import post

def test_transactional_outbox_rolls_back_with_business_transaction():
    with SessionLocal() as db:
        events.emit(db,'test.rollback',str(uuid4()),{})
        db.flush();db.rollback()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(OutboxEvent))==0

def test_database_event_dispatch_and_deduplication():
    with SessionLocal() as db,db.begin(): events.emit(db,'test.created',str(uuid4()),{'status':'READY'})
    assert events.dispatch_events()==1
    assert events.dispatch_events()==0
    with SessionLocal() as db,db.begin():
        item=db.scalar(select(OutboxEvent))
        assert item.published_at
        assert not events.apply_event(db,{'id':item.id,'type':item.event_type,'aggregate_id':item.aggregate_id,'payload':{}})
        assert db.scalar(select(func.count()).select_from(Activity))==1

def test_kafka_producer_adapter_marks_only_after_ack(monkeypatch):
    captured=[]
    class Future:
        def get(self,timeout): return True
    class FakeProducer:
        def send(self,topic,key,value): captured.append((topic,key,value));return Future()
    monkeypatch.setattr(get_settings(),'event_bus','kafka')
    monkeypatch.setattr(events,'producer',lambda:FakeProducer())
    with SessionLocal() as db,db.begin(): events.emit(db,'order.filled',str(uuid4()),{'user_id':'internal-identifier'})
    assert events.dispatch_events()==1
    assert captured[0][2]['schema_version']==1
    with SessionLocal() as db: assert db.scalar(select(OutboxEvent)).published_at

def test_kafka_failure_keeps_outbox_for_retry(monkeypatch):
    class BadProducer:
        def send(self,*args,**kwargs): raise ConnectionError('not persisted')
    monkeypatch.setattr(get_settings(),'event_bus','kafka')
    monkeypatch.setattr(events,'producer',lambda:BadProducer())
    with SessionLocal() as db,db.begin(): events.emit(db,'order.filled',str(uuid4()),{})
    assert events.dispatch_events()==0
    with SessionLocal() as db:
        item=db.scalar(select(OutboxEvent))
        assert item.published_at is None and item.attempts==1
        assert item.last_error=='ConnectionError'

def test_email_retry_and_encrypted_payload_purge(monkeypatch):
    with SessionLocal() as db,db.begin(): mail.queue_mail(db,'recipient@example.com','Test','sensitive-one-use-value')
    with SessionLocal() as db:
        assert 'sensitive-one-use-value' not in db.scalar(select(MailJob)).body_ciphertext
    original=mail.send_mail
    def fail(item): raise ConnectionError('Do not log this body')
    monkeypatch.setattr(mail,'send_mail',fail)
    assert mail.dispatch_mail()==0
    with SessionLocal() as db,db.begin():
        item=db.scalar(select(MailJob));assert item.attempts==1 and item.last_error=='ConnectionError';item.next_attempt_at=utcnow()-timedelta(seconds=1)
    monkeypatch.setattr(mail,'send_mail',original)
    assert mail.dispatch_mail()==1
    with SessionLocal() as db:
        item=db.scalar(select(MailJob));assert item.body_ciphertext is None and item.status=='SENT'

def test_resend_http_adapter_has_idempotency_key(monkeypatch):
    captured={}
    class Response:
        def raise_for_status(self): pass
    def fake(url,**kwargs): captured.update(url=url,**kwargs);return Response()
    monkeypatch.setattr(get_settings(),'email_backend','resend')
    monkeypatch.setattr(get_settings(),'resend_api_key','test-api-key')
    monkeypatch.setattr(mail.httpx,'post',fake)
    with SessionLocal() as db,db.begin(): mail.queue_mail(db,'recipient@example.com','Test','body')
    assert mail.dispatch_mail()==1
    assert captured['url']=='https://api.resend.com/emails'
    assert captured['headers']['Idempotency-Key'] and captured['json']['text']=='body'

def test_ai_offline_is_not_claimed_to_be_generative(trader):
    result=post(trader,'/api/ai/explain',{'topic':'book-order'})
    assert result.status_code==200 and result.json()['mode']=='offline'
    assert 'parked draft' in result.json()['text']
    assert post(trader,'/api/ai/explain',{'topic':'book-order','prompt':'private identity data'}).status_code==422

def test_ai_daily_quota_is_persisted(trader,monkeypatch):
    monkeypatch.setattr(get_settings(),'ai_daily_limit',1)
    assert post(trader,'/api/ai/explain',{'topic':'holdings'}).status_code==200
    assert post(trader,'/api/ai/explain',{'topic':'holdings'}).status_code==429

def test_openai_adapter_sends_no_identity_or_order_tools(trader,monkeypatch):
    from app.services import ai
    captured={}
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'output':[{'type':'message','content':[{'type':'output_text','text':'An educational explanation.'}]}]}
    def fake(url,**kwargs): captured.update(kwargs);return Response()
    monkeypatch.setattr(get_settings(),'ai_provider','openai')
    monkeypatch.setattr(get_settings(),'openai_api_key','test')
    monkeypatch.setattr(get_settings(),'openai_model','test-model')
    monkeypatch.setattr(ai.httpx,'post',fake)
    result=post(trader,'/api/ai/explain',{'topic':'limit-order'})
    assert result.status_code==200 and result.json()['mode']=='openai'
    assert captured['json']['store'] is False and 'tools' not in captured['json']
    assert 'trader@example.com' not in str(captured) and trader.user_id not in str(captured)

def test_migration_upgrade_downgrade_roundtrip(tmp_path,monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine
    target='sqlite:///'+str(tmp_path/'migrations.db')
    monkeypatch.setattr(get_settings(),'migration_database_url',target)
    cfg=Config('alembic.ini')
    command.upgrade(cfg,'head')
    eng=create_engine(target)
    assert {'orders','accounts','one_time_tokens','outbox_events'}.issubset(inspect(eng).get_table_names())
    command.downgrade(cfg,'base')
    assert 'orders' not in inspect(eng).get_table_names()
    command.upgrade(cfg,'head')
    eng.dispose()
