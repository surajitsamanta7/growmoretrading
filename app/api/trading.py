import csv
import io
import re
from datetime import date
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import get_db
from app.models import AIUsage, Order, User
from app.rate_limit import limit
from app.schemas import AIIn, OrderIn
from app.security import require_trader
from app.services import ai, trading

router = APIRouter(prefix='/api', tags=['paper trading'])

@router.get('/trading/snapshot')
def snapshot(user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('snapshot:' + user.id, 60)
    return trading.snapshot(db, user.id)

@router.get('/orders')
def orders(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200),
           user: User = Depends(require_trader), db: Session = Depends(get_db)):
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()).offset(offset).limit(limit)).all()
    return {'items': [trading.serialize_order(o) for o in rows]}

@router.post('/orders', status_code=201)
def create_order(data: OrderIn, idempotency_key: str = Header(..., alias='Idempotency-Key'),
                 user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('order:' + user.id, 30)
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', idempotency_key):
        raise HTTPException(422, 'Use a unique 16-64 character Idempotency-Key, such as a UUID.')
    order, replayed = trading.create_order(db, user.id, data, idempotency_key)
    db.commit()
    return {'order': trading.serialize_order(order), 'replayed': replayed}

@router.post('/orders/{order_id}/cancel')
def cancel(order_id: str, user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('order-action:' + user.id, 60)
    order = trading.cancel_order(db, user.id, order_id)
    db.commit()
    return {'order': trading.serialize_order(order)}

@router.post('/orders/{order_id}/activate')
def activate_book(order_id: str, user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('order-action:' + user.id, 60)
    order = trading.activate_book(db, user.id, order_id)
    db.commit()
    return {'order': trading.serialize_order(order)}

@router.get('/orders-export.csv')
def export_orders(user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('export:' + user.id, 5)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['order_id', 'symbol', 'side', 'type', 'quantity', 'limit_price', 'fill_price', 'status', 'created_at_utc'])
    for order in db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()).limit(10000)):
        writer.writerow([order.id, order.symbol, order.side, order.order_type, order.quantity,
                         order.limit_price, order.fill_price, order.status, order.created_at.isoformat()])
    return Response(output.getvalue(), media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename="growmoretrading-paper-orders.csv"'})

@router.post('/ai/explain')
def explain(data: AIIn, user: User = Depends(require_trader), db: Session = Depends(get_db)):
    limit('ai:' + user.id, 5)
    # SQL quota survives restarts and works across workers, unlike an in-memory daily counter.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    key = (user.id, date.today())
    usage = db.get(AIUsage, key)
    if not usage:
        usage = AIUsage(user_id=user.id, day=key[1], requests=0)
        db.add(usage)
    if usage.requests >= get_settings().ai_daily_limit:
        raise HTTPException(429, 'Daily educational assistant limit reached.')
    usage.requests += 1
    db.commit()  # Failed provider calls count too, preventing unbounded retries/cost.
    return ai.explain(data.topic)
