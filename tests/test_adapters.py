"""Boundary tests use fakes: they do not imply live provider/infrastructure validation."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.config import Settings, get_settings
from app.db import SessionLocal
from app.models import Instrument
from app.schemas import ActivateIn, OrderIn, ResetPasswordIn
from app.services import market

@pytest.fixture
def instrument():
    with SessionLocal() as db:
        return db.get(Instrument, 'RELIANCE')

@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setattr(get_settings(), 'market_data_provider', 'http')
    monkeypatch.setattr(get_settings(), 'market_data_url', 'https://gateway.example/quote')
    monkeypatch.setattr(get_settings(), 'market_data_api_key', 'fixture-key')
    payload = {'symbol':'RELIANCE','currency':'INR','last':'100.00','bid':'99.00','ask':'101.00',
               'previous_close':'98.00','volume':1000,'as_of':datetime.now(timezone.utc).isoformat(),
               'source':'MOCK GATEWAY','is_delayed':False,'simulated':False}
    calls = []
    class Response:
        def raise_for_status(self): pass
        def json(self): return payload
    def get(url, **kwargs):
        calls.append((url, kwargs))
        return Response()
    monkeypatch.setattr(market.httpx, 'get', get)
    return payload, calls

def test_normalized_gateway_contract_and_bearer(instrument, gateway):
    payload, calls = gateway
    quote = market.execution_quote(instrument)
    assert quote.last == Decimal('100.00') and quote.simulated is False
    assert calls[0][1]['params'] == {'symbol':'RELIANCE'}
    assert calls[0][1]['headers']['Authorization'] == 'Bearer fixture-key'
    assert calls[0][1]['follow_redirects'] is False

@pytest.mark.parametrize('field,value', [
    ('symbol','WRONG'),('currency','USD'),('simulated',True),('last','NaN'),
    ('last','Infinity'),('bid','102.00'),('volume',-1),('as_of','2026-01-01T12:00:00'),
])
def test_bad_gateway_quote_is_not_a_synthetic_fallback(instrument, gateway, field, value):
    payload, calls = gateway
    payload[field] = value
    with pytest.raises(HTTPException) as exc:
        market.get_quote(instrument)
    assert exc.value.status_code == 503

@pytest.mark.parametrize('change', ['stale','delayed','future'])
def test_gateway_freshness_gates_execution(instrument, gateway, change):
    payload, calls = gateway
    if change == 'stale': payload['as_of'] = (datetime.now(timezone.utc)-timedelta(minutes=2)).isoformat()
    if change == 'delayed': payload['is_delayed'] = True
    if change == 'future': payload['as_of'] = (datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()
    with pytest.raises(HTTPException) as exc:
        market.execution_quote(instrument)
    assert exc.value.status_code == (503 if change == 'future' else 409)

def test_gateway_network_failure_never_calls_demo(instrument, gateway, monkeypatch):
    def fail(*args, **kwargs): raise ConnectionError('fixture outage')
    def forbidden(*args, **kwargs): raise AssertionError('A synthetic fallback was attempted')
    monkeypatch.setattr(market.httpx, 'get', fail)
    monkeypatch.setattr(market, 'demo_quote', forbidden)
    with pytest.raises(HTTPException) as exc: market.get_quote(instrument)
    assert exc.value.status_code == 503

def test_cached_gateway_quote_is_revalidated(instrument, gateway, monkeypatch):
    payload, calls = gateway
    class Cache:
        data = {}
        def get(self,key): return self.data.get(key)
        def setex(self,key,ttl,value): self.data[key] = value
    cache = Cache()
    monkeypatch.setattr(market, 'redis_client', lambda:cache)
    quote = market.get_quote(instrument)
    assert len(calls)==1
    assert market.get_quote(instrument).last==quote.last and len(calls)==1
    key='gmt:quote:http:RELIANCE'
    cache.data[key] = quote.model_copy(update={'symbol':'WRONG'}).model_dump_json()
    assert market.get_quote(instrument).symbol=='RELIANCE' and len(calls)==2

def test_redis_throttle_atomic_script_and_limit(monkeypatch):
    from app import rate_limit
    class Cache:
        calls = 0
        def eval(self,script,num_keys,key,ttl):
            assert 'INCR' in script and 'EXPIRE' in script and num_keys==1
            self.calls += 1
            return self.calls
    monkeypatch.setattr(rate_limit,'redis_client',lambda:CacheInstance)
    CacheInstance=Cache()
    rate_limit.limit('fixture',1)
    with pytest.raises(HTTPException) as exc: rate_limit.limit('fixture',1)
    assert exc.value.status_code==429 and 'Retry-After' in exc.value.headers

def test_configured_redis_outage_fails_closed_in_production(monkeypatch):
    from app import rate_limit
    class Cache:
        def eval(self,*args): raise ConnectionError('fixture')
    monkeypatch.setattr(rate_limit,'redis_client',lambda:Cache())
    monkeypatch.setattr(get_settings(),'app_env','production')
    with pytest.raises(HTTPException) as exc: rate_limit.limit('fixture',10)
    assert exc.value.status_code==503

@pytest.mark.parametrize('patch', [
    {'public_base_url':'http://example.com'}, {'secure_cookies':False},
    {'database_url':'sqlite:///bad.db'}, {'email_backend':'smtp','smtp_starttls':False},
    {'public_base_url':'https://example.com/path'}, {'public_base_url':'https://example.com?x=1'},
    {'public_base_url':'https://user:password@example.com'}, {'worker_interval_seconds':0},
])
def test_production_configuration_rejects_unsafe_or_broken_values(patch):
    values=get_settings().model_dump()
    values.update(app_env='production',public_base_url='https://example.com',secure_cookies=True,
                  database_url='postgresql+psycopg://test:unused@localhost/demo',email_backend='resend',resend_api_key='fixture-key')
    values.update(patch)
    with pytest.raises(ValidationError): Settings(**values)

def test_password_spaces_are_not_silently_trimmed():
    password='  Strong-Password-7841  '
    token='t'*50
    assert ResetPasswordIn(token=token,new_password=password).new_password==password
    assert ActivateIn(token=token,login_id='GMT0001',temporary_password=' Temp-Password-7841 ',new_password=password).temporary_password==' Temp-Password-7841 '

def test_equivalent_limit_prices_have_identical_idempotency_payload():
    common={'symbol':'RELIANCE','side':'BUY','order_type':'LIMIT','quantity':1}
    assert OrderIn(**common,limit_price='95').model_dump_json()==OrderIn(**common,limit_price='95.00').model_dump_json()
