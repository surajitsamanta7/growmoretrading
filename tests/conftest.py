"""Tests NEVER use the application's DATABASE_URL; PostgreSQL requires a *_test DB."""
import base64
import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

TEST_DATABASE_URL = os.getenv('TEST_DATABASE_URL', 'sqlite:///' + str(Path(tempfile.mkdtemp()) / 'gmt_test.db'))
if TEST_DATABASE_URL.startswith(('postgres',)) and not urlparse(TEST_DATABASE_URL).path.endswith('_test'):
    raise RuntimeError('Refusing destructive tests: TEST_DATABASE_URL must name a database ending in _test.')
os.environ.update(APP_ENV='test', PUBLIC_BASE_URL='http://localhost:8000', SECURE_COOKIES='false',
    APP_SECRET=secrets.token_urlsafe(48), FIELD_ENCRYPTION_KEY=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    DATABASE_URL=TEST_DATABASE_URL, MIGRATION_DATABASE_URL='', REDIS_URL='', EVENT_BUS='database',
    EMAIL_BACKEND='memory', RUN_INLINE_WORKER='false', AI_PROVIDER='offline', MARKET_DATA_PROVIDER='demo',
    BOOTSTRAP_ADMIN_EMAIL='admin@example.com', BOOTSTRAP_ADMIN_PASSWORD='TestOnly-Administrator-8472')
from app.db import Base, SessionLocal, engine
from app.main import app
from app.cli import bootstrap
from app.models import Account, User
from app.rate_limit import _buckets
from app.security import hash_password
from app.services.mail import TEST_MAILBOX

PASSWORD = 'TestOnly-Trader-8472'

def post(client, path, data=None, **kwargs):
    headers = {'X-CSRF-Token': client.cookies.get('gmt_csrf', ''), **kwargs.pop('headers', {})}
    return client.post(path, json={} if data is None else data, headers=headers, **kwargs)

def new_client():
    client = TestClient(app, base_url='http://localhost:8000')
    client.get('/api/auth/csrf')
    return client

def make_user(email='trader@example.com', login_id='GMTTEST0001'):
    with SessionLocal() as db, db.begin():
        user = User(login_id=login_id, email=email, full_name='Test Trader', password_hash=hash_password(PASSWORD),
                    role='user', is_active=True, must_change_password=False)
        db.add(user)
        db.flush()
        db.add(Account(user_id=user.id, cash=Decimal('1000000')))
    return user.id

@pytest.fixture(autouse=True)
def isolated_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    _buckets.clear()
    TEST_MAILBOX.clear()
    bootstrap()
    yield
    engine.dispose()

@pytest.fixture
def client():
    with new_client() as client:
        yield client

@pytest.fixture
def admin(client):
    response = post(client, '/api/auth/login', {'identifier':'ADMIN','password':'TestOnly-Administrator-8472'})
    assert response.status_code == 200, response.text
    return client

@pytest.fixture
def trader(client):
    user_id = make_user()
    response = post(client, '/api/auth/login', {'identifier':'GMTTEST0001','password':PASSWORD})
    assert response.status_code == 200, response.text
    client.user_id = user_id
    return client

@pytest.fixture
def prices(monkeypatch):
    from datetime import datetime, timezone
    from app.services import market, trading
    values = {'bid':'99.00','ask':'101.00','last':'100.00','delayed':False,'time':None}
    def quote(instrument):
        return market.Quote(symbol=instrument.symbol, currency=instrument.currency,
            last=Decimal(values['last']),bid=Decimal(values['bid']),ask=Decimal(values['ask']),
            previous_close=Decimal('100'),volume=1000, as_of=values['time'] or datetime.now(timezone.utc),
            source='TEST SYNTHETIC', simulated=True, is_delayed=values['delayed'])
    monkeypatch.setattr(market, 'get_quote', quote)
    monkeypatch.setattr(trading, 'get_quote', quote)
    # execution_quote still performs real stale/delayed validation around the substituted provider.
    yield values
