"""Long-only, all-or-none paper execution. NOT a broker or exchange gateway.
All mutating paths lock Account -> Order -> Position, serializing each customer's
cash and holdings on PostgreSQL. SQLite is only for single-process tests/previews.
"""
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import iso, utcnow
from app.models import Account, Instrument, Order, Position, Settlement
from app.schemas import OrderIn
from app.services.events import emit
from app.services.market import execution_quote, get_quote, money

ZERO = Decimal('0')

def account_lock(db: Session, user_id: str) -> Account:
    account = db.scalar(select(Account).where(Account.user_id == user_id).with_for_update())
    if not account:
        raise HTTPException(403, 'No paper account is available.')
    return account

def instrument_for_order(db: Session, symbol: str, quantity: int) -> Instrument:
    instrument = db.get(Instrument, symbol)
    if not instrument:
        raise HTTPException(404, 'Unknown instrument.')
    if not instrument.paper_tradable or instrument.segment != 'EQUITY' or instrument.currency != 'INR':
        raise HTTPException(422, 'This instrument is reference-only. Paper execution supports INR equities only.')
    if quantity % instrument.lot_size:
        raise HTTPException(422, f'Quantity must be a multiple of {instrument.lot_size}.')
    return instrument

def next_weekday(day: date) -> date:
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day

def serialize_order(order: Order) -> dict:
    return {'id': order.id, 'symbol': order.symbol, 'side': order.side, 'order_type': order.order_type,
            'quantity': order.quantity, 'limit_price': str(order.limit_price) if order.limit_price is not None else None,
            'status': order.status, 'fill_price': str(order.fill_price) if order.fill_price is not None else None,
            'reserved_cash': str(order.reserved_cash), 'reserved_quantity': order.reserved_quantity,
            'created_at': iso(order.created_at), 'filled_at': iso(order.filled_at)}

def order_event(db: Session, order: Order, suffix: str) -> None:
    emit(db, 'order.' + suffix, order.id, {'user_id': order.user_id, 'symbol': order.symbol,
         'side': order.side, 'quantity': order.quantity, 'status': order.status,
         'fill_price': str(order.fill_price) if order.fill_price else None})

def position_lock(db: Session, user_id: str, symbol: str) -> Position | None:
    return db.scalar(select(Position).where(Position.user_id == user_id, Position.symbol == symbol).with_for_update())

def release_reservation(account: Account, order: Order, position: Position | None) -> None:
    account.reserved_cash -= order.reserved_cash
    if order.reserved_quantity and position:
        position.reserved_quantity -= order.reserved_quantity
    order.reserved_cash = ZERO
    order.reserved_quantity = 0

def fill(db: Session, account: Account, order: Order, price: Decimal) -> None:
    price = money(price)
    total = money(price * order.quantity)
    position = position_lock(db, order.user_id, order.symbol)
    release_reservation(account, order, position)
    if order.side == 'BUY':
        if account.cash - account.reserved_cash < total:
            raise HTTPException(422, 'Insufficient available paper cash.')
        if not position:
            position = Position(user_id=order.user_id, symbol=order.symbol, quantity=0,
                                reserved_quantity=0, average_cost=ZERO)
            db.add(position)
        new_quantity = position.quantity + order.quantity
        position.average_cost = ((position.average_cost * position.quantity + total) / new_quantity).quantize(Decimal('0.000001'))
        position.quantity = new_quantity
        account.cash -= total
    else:
        if not position or position.quantity - position.reserved_quantity < order.quantity:
            raise HTTPException(422, 'Insufficient available holdings. Short selling is not supported.')
        account.cash += total
        account.realized_pnl += money((price - position.average_cost) * order.quantity)
        position.quantity -= order.quantity
        if position.quantity == 0:
            position.average_cost = ZERO
    order.status, order.fill_price, order.filled_at = 'FILLED', price, utcnow()
    trade_day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    db.add(Settlement(order_id=order.id, user_id=order.user_id, due_date=next_weekday(trade_day),
                      amount=-total if order.side == 'BUY' else total))
    order_event(db, order, 'filled')

def submit(db: Session, account: Account, order: Order, instrument: Instrument) -> None:
    quote = execution_quote(instrument)
    price = money(quote.ask if order.side == 'BUY' else quote.bid)
    marketable = order.order_type == 'MARKET' or (order.side == 'BUY' and price <= order.limit_price) or (order.side == 'SELL' and price >= order.limit_price)
    if marketable:
        fill(db, account, order, price)
    else:
        if order.side == 'BUY':
            reserve = money(order.limit_price * order.quantity)
            if account.cash - account.reserved_cash < reserve:
                raise HTTPException(422, 'Insufficient available paper cash for this limit order.')
            order.reserved_cash = reserve
            account.reserved_cash += reserve
        else:
            position = position_lock(db, order.user_id, order.symbol)
            if not position or position.quantity - position.reserved_quantity < order.quantity:
                raise HTTPException(422, 'Insufficient available holdings for this limit order.')
            order.reserved_quantity = order.quantity
            position.reserved_quantity += order.quantity
        order.status = 'OPEN'
        order_event(db, order, 'opened')

def create_order(db: Session, user_id: str, data: OrderIn, key: str) -> tuple[Order, bool]:
    account = account_lock(db, user_id)
    request_hash = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    previous = db.scalar(select(Order).where(Order.user_id == user_id, Order.idempotency_key == key))
    if previous:
        if previous.request_hash != request_hash:
            raise HTTPException(409, 'This idempotency key was already used for a different request.')
        return previous, True
    instrument = instrument_for_order(db, data.symbol, data.quantity)
    order = Order(user_id=user_id, **data.model_dump(), status='BOOKED' if data.order_type == 'BOOK' else 'NEW',
                  reserved_cash=ZERO, reserved_quantity=0, idempotency_key=key, request_hash=request_hash)
    db.add(order)
    db.flush()
    if data.order_type == 'BOOK':
        # A parked draft: no cash/holdings are reserved until explicit activation.
        order_event(db, order, 'booked')
    else:
        submit(db, account, order, instrument)
    return order, False

def owned_order(db: Session, user_id: str, order_id: str) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user_id).with_for_update())
    if not order:
        raise HTTPException(404, 'Order not found.')
    return order

def cancel_order(db: Session, user_id: str, order_id: str) -> Order:
    account = account_lock(db, user_id)
    order = owned_order(db, user_id, order_id)
    if order.status == 'CANCELLED':
        return order
    if order.status not in ('OPEN', 'BOOKED'):
        raise HTTPException(409, 'Only open or booked orders can be cancelled.')
    release_reservation(account, order, position_lock(db, user_id, order.symbol))
    order.status = 'CANCELLED'
    order_event(db, order, 'cancelled')
    return order

def activate_book(db: Session, user_id: str, order_id: str) -> Order:
    account = account_lock(db, user_id)
    order = owned_order(db, user_id, order_id)
    if order.status != 'BOOKED':
        raise HTTPException(409, 'Only a booked order can be activated.')
    order.order_type = 'LIMIT' if order.limit_price is not None else 'MARKET'
    instrument = instrument_for_order(db, order.symbol, order.quantity)
    submit(db, account, order, instrument)
    return order

def match_order(db: Session, user_id: str, order_id: str) -> bool:
    account = account_lock(db, user_id)
    order = owned_order(db, user_id, order_id)
    if order.status != 'OPEN':
        return False
    instrument = instrument_for_order(db, order.symbol, order.quantity)
    quote = execution_quote(instrument)
    price = money(quote.ask if order.side == 'BUY' else quote.bid)
    if (order.side == 'BUY' and price <= order.limit_price) or (order.side == 'SELL' and price >= order.limit_price):
        fill(db, account, order, price)
        return True
    return False

def snapshot(db: Session, user_id: str) -> dict:
    account = db.get(Account, user_id)
    if not account:
        raise HTTPException(403, 'No paper account.')
    instruments = db.scalars(select(Instrument).order_by(Instrument.segment, Instrument.symbol)).all()
    quotes, prices = [], {}
    for instrument in instruments:
        info = {'symbol': instrument.symbol, 'name': instrument.name, 'segment': instrument.segment,
                'currency': instrument.currency, 'lot_size': instrument.lot_size, 'paper_tradable': instrument.paper_tradable,
                'maturity_date': str(instrument.maturity_date) if instrument.maturity_date else None,
                'strike': str(instrument.strike) if instrument.strike is not None else None,
                'option_right': instrument.option_right, 'description': instrument.description}
        try:
            quote = get_quote(instrument)
            info['quote'] = quote.public()
            if not info['quote']['stale']:
                prices[instrument.symbol] = quote.last
        except HTTPException:
            info['quote'] = None
        quotes.append(info)
    positions = db.scalars(select(Position).where(Position.user_id == user_id, Position.quantity > 0)).all()
    holdings, market_value, unrealized, complete = [], ZERO, ZERO, True
    for pos in positions:
        last = prices.get(pos.symbol)
        value = money(last * pos.quantity) if last is not None else None
        pnl = money((last - pos.average_cost) * pos.quantity) if last is not None else None
        if last is None:
            complete = False
        else:
            market_value += value
            unrealized += pnl
        holdings.append({'symbol': pos.symbol, 'quantity': pos.quantity, 'available_quantity': pos.quantity - pos.reserved_quantity,
                         'average_cost': str(pos.average_cost), 'last': str(last) if last is not None else None,
                         'market_value': str(value) if value is not None else None, 'unrealized_pnl': str(pnl) if pnl is not None else None})
    orders = db.scalars(select(Order).where(Order.user_id == user_id).order_by(Order.created_at.desc()).limit(200)).all()
    settlements = db.scalars(select(Settlement).where(Settlement.user_id == user_id).order_by(Settlement.created_at.desc()).limit(100)).all()
    return {'paper_only': True, 'account': {'cash': str(account.cash), 'reserved_cash': str(account.reserved_cash),
            'available_cash': str(account.cash - account.reserved_cash), 'currency': account.currency,
            'market_value': str(market_value) if complete else None, 'equity': str(account.cash + market_value) if complete else None,
            'unrealized_pnl': str(unrealized) if complete else None, 'realized_pnl': str(account.realized_pnl), 'valuation_complete': complete},
            'instruments': quotes, 'holdings': holdings, 'orders': [serialize_order(o) for o in orders],
            'settlements': [{'id': x.id, 'order_id': x.order_id, 'due_date': str(x.due_date), 'amount': str(x.amount), 'status': x.status} for x in settlements],
            'server_time': iso(utcnow())}
