"""Core relational model; money uses NUMERIC, never binary floating point."""
from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base, utcnow

def uid() -> str:
    return str(uuid4())

class Application(Base):
    __tablename__ = 'applications'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(String(1000), default='')
    status: Mapped[str] = mapped_column(String(24), default='REQUESTED', index=True)
    identity_ciphertext: Mapped[str | None] = mapped_column(Text)
    review_note: Mapped[str] = mapped_column(String(500), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    login_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default='user')
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    application_id: Mapped[str | None] = mapped_column(ForeignKey('applications.id'), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class LoginSession(Base):
    __tablename__ = 'login_sessions'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class OneTimeToken(Base):
    __tablename__ = 'one_time_tokens'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(20))
    application_id: Mapped[str | None] = mapped_column(ForeignKey('applications.id'), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class Account(Base):
    __tablename__ = 'accounts'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), primary_key=True)
    cash: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    reserved_cash: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal('0'))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal('0'))
    currency: Mapped[str] = mapped_column(String(3), default='INR')
    __table_args__ = (CheckConstraint('cash >= 0'), CheckConstraint('reserved_cash >= 0'),
                      CheckConstraint('cash >= reserved_cash'))

class Instrument(Base):
    __tablename__ = 'instruments'
    symbol: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    segment: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3), default='INR')
    exchange: Mapped[str] = mapped_column(String(30), default='SIMULATED')
    reference_price: Mapped[Decimal] = mapped_column(Numeric(20, 4))
    lot_size: Mapped[int] = mapped_column(Integer, default=1)
    paper_tradable: Mapped[bool] = mapped_column(Boolean, default=False)
    maturity_date: Mapped[date | None] = mapped_column(Date)
    strike: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    option_right: Mapped[str | None] = mapped_column(String(4))
    description: Mapped[str] = mapped_column(String(300), default='')

class Position(Base):
    __tablename__ = 'positions'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey('instruments.symbol'), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal('0'))
    __table_args__ = (CheckConstraint('quantity >= 0'), CheckConstraint('reserved_quantity >= 0'),
                      CheckConstraint('quantity >= reserved_quantity'))

class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    symbol: Mapped[str] = mapped_column(ForeignKey('instruments.symbol'))
    side: Mapped[str] = mapped_column(String(4))
    order_type: Mapped[str] = mapped_column(String(8))
    quantity: Mapped[int] = mapped_column(Integer)
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    status: Mapped[str] = mapped_column(String(16), index=True)
    fill_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    reserved_cash: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal('0'))
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (UniqueConstraint('user_id', 'idempotency_key', name='uq_order_idempotency'),
                      CheckConstraint('quantity > 0'))

class Settlement(Base):
    __tablename__ = 'settlements'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    order_id: Mapped[str] = mapped_column(ForeignKey('orders.id'), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    status: Mapped[str] = mapped_column(String(24), default='PENDING_SIMULATED')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class OutboxEvent(Base):
    __tablename__ = 'outbox_events'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    event_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[str] = mapped_column(String(36))
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_error: Mapped[str] = mapped_column(String(120), default='')

class Activity(Base):
    __tablename__ = 'activities'
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[str] = mapped_column(String(36))
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

class MailJob(Base):
    __tablename__ = 'mail_jobs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    recipient: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(160))
    body_ciphertext: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default='PENDING', index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_error: Mapped[str] = mapped_column(String(120), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)

class AIUsage(Base):
    __tablename__ = 'ai_usage'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    requests: Mapped[int] = mapped_column(Integer, default=0)
