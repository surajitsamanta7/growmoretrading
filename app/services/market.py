"""Synthetic prices by default; optional licensed HTTPS quote gateway. No silent fallback."""
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.config import get_settings
from app.models import Instrument
from app.rate_limit import redis_client

CENT = Decimal('0.01')
def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)

class Quote(BaseModel):
    model_config = ConfigDict(extra='ignore', allow_inf_nan=False)
    symbol: str
    currency: str
    last: Decimal = Field(gt=0)
    bid: Decimal = Field(gt=0)
    ask: Decimal = Field(gt=0)
    previous_close: Decimal = Field(gt=0)
    volume: int = Field(ge=0)
    as_of: datetime
    source: str = Field(min_length=1, max_length=80)
    is_delayed: bool
    simulated: bool = False
    @model_validator(mode='after')
    def coherent(self):
        if self.bid > self.ask:
            raise ValueError('Bid must not exceed ask.')
        if self.as_of.tzinfo is None:
            raise ValueError('Quote timestamps must have a timezone.')
        if (self.as_of - datetime.now(timezone.utc)).total_seconds() > 5:
            raise ValueError('Quote timestamp is in the future.')
        return self
    def public(self) -> dict:
        data = self.model_dump(mode='json')
        data['change_pct'] = str(money((self.last - self.previous_close) / self.previous_close * 100))
        data['stale'] = (datetime.now(timezone.utc) - self.as_of).total_seconds() > get_settings().quote_max_age_seconds
        return data

def demo_quote(instrument: Instrument) -> Quote:
    stamp = int(time.time() // 3) * 3
    seed = int(hashlib.sha256(instrument.symbol.encode()).hexdigest()[:8], 16)
    offset = math.sin(stamp / 37 + seed % 100) * 0.007 + math.sin(stamp / 113 + seed % 50) * 0.003
    price = money(instrument.reference_price * Decimal(str(1 + offset)))
    spread = max(CENT, money(price * Decimal('0.0003')))
    return Quote(symbol=instrument.symbol, currency=instrument.currency, last=price,
                 bid=money(price - spread), ask=money(price + spread),
                 previous_close=instrument.reference_price, volume=100000 + (stamp + seed) % 90000,
                 as_of=datetime.fromtimestamp(stamp, timezone.utc), source='SYNTHETIC DEMO',
                 is_delayed=False, simulated=True)

def get_quote(instrument: Instrument) -> Quote:
    s = get_settings()
    if s.market_data_provider == 'demo':
        # Deterministic across API/worker processes; Redis still caches the normalized payload.
        quote = demo_quote(instrument)
        cache = redis_client()
        if cache:
            try:
                cache.setex('gmt:quote:demo:' + instrument.symbol, 5, quote.model_dump_json())
            except Exception:
                pass  # Quotes can be recomputed; Redis is not the source of financial truth.
        return quote
    cache = redis_client()
    key = 'gmt:quote:http:' + instrument.symbol
    try:
        cached = cache.get(key) if cache else None
    except Exception:
        cached = None
    if cached:
        try:
            quote = Quote.model_validate_json(cached)
            if quote.symbol == instrument.symbol and quote.currency == instrument.currency and not quote.simulated and not quote.public()['stale']:
                return quote
        except Exception:
            pass
    try:
        headers = {'Authorization': 'Bearer ' + s.market_data_api_key} if s.market_data_api_key else {}
        response = httpx.get(s.market_data_url, params={'symbol': instrument.symbol}, headers=headers, timeout=5,
                             follow_redirects=False)
        response.raise_for_status()
        quote = Quote.model_validate(response.json())
        if quote.symbol != instrument.symbol or quote.currency != instrument.currency or quote.simulated:
            raise ValueError('Quote instrument, currency or source mismatch.')
        if cache:
            try:
                cache.setex(key, 3, quote.model_dump_json())
            except Exception:
                pass
        return quote
    except Exception as exc:
        raise HTTPException(503, 'Market data unavailable. No order was executed using a fallback price.') from exc

def execution_quote(instrument: Instrument) -> Quote:
    quote = get_quote(instrument)
    if quote.public()['stale'] or quote.is_delayed:
        raise HTTPException(409, 'Fresh, non-delayed quotes are required for paper execution.')
    return quote
