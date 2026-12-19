from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from app.db import SessionLocal, engine
from app.models import Account, Order, Position, Settlement
from app.schemas import OrderIn
from app.services.trading import create_order, next_weekday
from app.worker import match_limits, settle_due
from tests.conftest import PASSWORD, make_user, new_client, post

BASE={'symbol':'RELIANCE','side':'BUY','order_type':'MARKET','quantity':10,'limit_price':None}
def order(client,data=None,key=None):
    return post(client,'/api/orders',data or BASE,headers={'Idempotency-Key':key or str(uuid4())})

def test_market_buy_sell_and_positions(trader,prices):
    result=order(trader)
    assert result.status_code==201,result.text
    assert result.json()['order']['status']=='FILLED' and result.json()['order']['fill_price']=='101.00'
    sell=order(trader,{**BASE,'side':'SELL','quantity':4})
    assert sell.status_code==201 and sell.json()['order']['fill_price']=='99.00'
    data=trader.get('/api/trading/snapshot').json()
    assert data['account']['cash']=='999386.00'
    assert data['account']['realized_pnl']=='-8.00'
    assert data['holdings'][0]['quantity']==6
    assert len(data['settlements'])==2

def test_idempotency_replays_without_duplicate_fill(trader,prices):
    key=str(uuid4())
    first=order(trader,key=key)
    replay=order(trader,key=key)
    assert first.status_code==replay.status_code==201
    assert first.json()['order']['id']==replay.json()['order']['id']
    assert replay.json()['replayed'] is True
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Order))==1
        assert db.get(Account,trader.user_id).cash==Decimal('998990.00')

def test_idempotency_conflict(trader,prices):
    key=str(uuid4());assert order(trader,key=key).status_code==201
    assert order(trader,{**BASE,'quantity':11},key=key).status_code==409

def test_insufficient_cash_rolls_back_order(trader,prices):
    response=order(trader,{**BASE,'quantity':100000})
    assert response.status_code==422
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Order))==0
        assert db.get(Account,trader.user_id).cash==Decimal('1000000')

def test_short_selling_rejected(trader,prices):
    assert order(trader,{**BASE,'side':'SELL'}).status_code==422

def test_limit_reservation_and_better_price_fill(trader,prices):
    response=order(trader,{**BASE,'order_type':'LIMIT','limit_price':'95.00'})
    assert response.status_code==201 and response.json()['order']['status']=='OPEN'
    with SessionLocal() as db:
        assert db.get(Account,trader.user_id).reserved_cash==Decimal('950.00')
    assert match_limits()==0
    prices.update(ask='94.00',bid='93.00',last='93.50')
    assert match_limits()==1
    with SessionLocal() as db:
        account=db.get(Account,trader.user_id)
        assert account.reserved_cash==0 and account.cash==Decimal('999060.00')
        assert db.get(Order,response.json()['order']['id']).fill_price==Decimal('94.00')
    assert match_limits()==0

def test_cancel_limit_releases_cash(trader,prices):
    result=order(trader,{**BASE,'order_type':'LIMIT','limit_price':'80.00'}).json()['order']
    assert post(trader,f"/api/orders/{result['id']}/cancel").status_code==200
    assert post(trader,f"/api/orders/{result['id']}/cancel").status_code==200
    with SessionLocal() as db:
        assert db.get(Account,trader.user_id).reserved_cash==0

def test_sell_reservation_prevents_overselling(trader,prices):
    assert order(trader).status_code==201
    limit_order=order(trader,{**BASE,'side':'SELL','quantity':7,'order_type':'LIMIT','limit_price':'110.00'})
    assert limit_order.status_code==201 and limit_order.json()['order']['status']=='OPEN'
    assert order(trader,{**BASE,'side':'SELL','quantity':4}).status_code==422
    identifier=limit_order.json()['order']['id']
    assert post(trader,f'/api/orders/{identifier}/cancel').status_code==200
    assert order(trader,{**BASE,'side':'SELL','quantity':4}).status_code==201

def test_book_is_unreserved_then_activated(trader,prices):
    result=order(trader,{**BASE,'order_type':'BOOK'}).json()['order']
    assert result['status']=='BOOKED'
    with SessionLocal() as db:
        assert db.get(Account,trader.user_id).reserved_cash==0
        assert db.get(Account,trader.user_id).cash==Decimal('1000000')
    activated=post(trader,f"/api/orders/{result['id']}/activate")
    assert activated.status_code==200 and activated.json()['order']['status']=='FILLED'
    assert activated.json()['order']['order_type']=='MARKET'
    assert post(trader,f"/api/orders/{result['id']}/activate").status_code==409

def test_book_activation_rechecks_funds_and_rollback_preserves_draft(trader,prices):
    result=order(trader,{**BASE,'order_type':'BOOK','quantity':100000}).json()['order']
    assert post(trader,f"/api/orders/{result['id']}/activate").status_code==422
    with SessionLocal() as db:
        saved=db.get(Order,result['id'])
        assert saved.status=='BOOKED' and saved.order_type=='BOOK'

def test_book_with_limit_activates_as_limit(trader,prices):
    result=order(trader,{**BASE,'order_type':'BOOK','limit_price':'70.00'}).json()['order']
    response=post(trader,f"/api/orders/{result['id']}/activate")
    assert response.status_code==200
    assert response.json()['order']['order_type']=='LIMIT' and response.json()['order']['status']=='OPEN'

def test_filled_order_cannot_be_cancelled(trader,prices):
    result=order(trader).json()['order']
    assert post(trader,f"/api/orders/{result['id']}/cancel").status_code==409

@pytest.mark.parametrize('symbol',['NIFTY-SIM-CALL','NIFTY-SIM-FUT','USDINR-SIM-FUT','EURINR-SPOT'])
def test_reference_instruments_cannot_execute(trader,prices,symbol):
    assert order(trader,{**BASE,'symbol':symbol}).status_code==422

@pytest.mark.parametrize('change',[{'quantity':0},{'quantity':-1},{'quantity':1.5},{'quantity':'5'},
    {'order_type':'LIMIT','limit_price':None},{'order_type':'LIMIT','limit_price':'NaN'},
    {'order_type':'LIMIT','limit_price':'10.001'},{'order_type':'MARKET','limit_price':'100'}])
def test_invalid_order_parameters(trader,prices,change):
    assert order(trader,{**BASE,**change}).status_code==422

def test_stale_and_delayed_quotes_fail_closed(trader,prices):
    prices['time']=datetime.now(timezone.utc)-timedelta(minutes=2)
    assert order(trader).status_code==409
    prices['time']=None;prices['delayed']=True
    assert order(trader).status_code==409

def test_another_customer_cannot_cancel_order(trader,prices):
    result=order(trader,{**BASE,'order_type':'BOOK'}).json()['order']
    make_user('other@example.com','GMTOTHER')
    other=new_client()
    assert post(other,'/api/auth/login',{'identifier':'GMTOTHER','password':PASSWORD}).status_code==200
    assert post(other,f"/api/orders/{result['id']}/cancel").status_code==404
    assert other.get('/api/orders').json()['items']==[]
    other.close()

def test_settlement_marker_is_illustrative_and_idempotent(trader,prices):
    order(trader)
    with SessionLocal() as db,db.begin():
        row=db.scalar(select(Settlement));row.due_date=date.today()-timedelta(days=2)
    settle_due();settle_due()
    with SessionLocal() as db:
        assert db.scalar(select(Settlement)).status=='SETTLED_SIMULATED'
        assert db.get(Account,trader.user_id).cash==Decimal('998990.00')
    assert next_weekday(date(2026,12,18))==date(2026,12,21)

def test_export_is_owned_csv(trader,prices):
    order(trader)
    response=trader.get('/api/orders-export.csv')
    assert response.status_code==200 and 'text/csv' in response.headers['content-type']
    assert 'RELIANCE' in response.text and 'FILLED' in response.text

@pytest.mark.postgres
def test_concurrent_buys_cannot_overspend(trader,prices):
    if engine.dialect.name!='postgresql': pytest.skip('PostgreSQL row-lock concurrency test; SQLite does not support FOR UPDATE.')
    with SessionLocal() as db,db.begin(): db.get(Account,trader.user_id).cash=Decimal('150')
    barrier=Barrier(2)
    def place():
        barrier.wait()
        try:
            with SessionLocal() as db,db.begin(): create_order(db,trader.user_id,OrderIn(**{**BASE,'quantity':1}),str(uuid4()))
            return 'filled'
        except HTTPException as exc:
            assert exc.status_code==422
            return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(lambda _:place(),range(2)))
    assert sorted(results)==['filled','rejected']
    with SessionLocal() as db:
        assert db.get(Account,trader.user_id).cash==Decimal('49')
        assert db.get(Position,(trader.user_id,'RELIANCE')).quantity==1

@pytest.mark.postgres
def test_concurrent_idempotency_creates_one_order(trader,prices):
    if engine.dialect.name!='postgresql': pytest.skip('PostgreSQL row-lock concurrency test.')
    barrier=Barrier(2);key=str(uuid4())
    def place():
        barrier.wait()
        with SessionLocal() as db,db.begin():
            result,replayed=create_order(db,trader.user_id,OrderIn(**BASE),key)
            return result.id
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(lambda _:place(),range(2)))
    assert results[0]==results[1]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Order))==1
