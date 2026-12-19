"""Redis-backed fixed-window limits with an explicit single-process demo fallback."""
import hashlib
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from fastapi import HTTPException, Request
from app.config import get_settings

_lock = threading.Lock()
_buckets: OrderedDict[str, tuple[int, float]] = OrderedDict()

@lru_cache
def redis_client():
    url = get_settings().redis_url
    if not url:
        return None
    from redis import Redis
    return Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

def limit(key: str, maximum: int, window: int = 60) -> None:
    now = time.time()
    bucket = f'gmt:rate:{hashlib.sha256(key.encode()).hexdigest()}:{int(now // window)}'
    client = redis_client()
    if client is not None:
        try:
            # Atomic increment and expiry; a crash cannot leave an immortal counter.
            count = client.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n", 1, bucket, window + 1)
        except Exception:
            if get_settings().app_env == 'production':
                raise HTTPException(503, 'Rate-limit service unavailable. Try again later.')
            count = _local(bucket, now, window)
    else:
        count = _local(bucket, now, window)
    if count > maximum:
        raise HTTPException(429, 'Too many requests. Try again later.', headers={'Retry-After': str(window)})

def _local(key: str, now: float, window: int) -> int:
    with _lock:
        count, expires = _buckets.get(key, (0, now + window + 1))
        count = count + 1 if expires > now else 1
        _buckets[key] = (count, expires if expires > now else now + window + 1)
        _buckets.move_to_end(key)
        while len(_buckets) > 10000:
            _buckets.popitem(last=False)
        return count

def ip_key(request: Request) -> str:
    # Do NOT blindly accept X-Forwarded-For supplied by a browser.
    return request.client.host if request.client else 'unknown'
