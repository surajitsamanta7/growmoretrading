"""Opaque server-side sessions, Argon2 passwords and purpose-bound one-use links."""
import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from functools import lru_cache
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import LoginSession, OneTimeToken, User

hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = hasher.hash('not-a-real-user-' + secrets.token_urlsafe(16))

def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def hash_password(password: str) -> str:
    return hasher.hash(password)

def verify_password(password: str, encoded: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False

def validate_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError('Use a password between 12 and 128 characters.')
    if not any(c.islower() for c in password) or not any(c.isupper() for c in password) or not any(c.isdigit() for c in password):
        raise ValueError('Include uppercase and lowercase letters and a number.')
    return password

@lru_cache
def cipher() -> Fernet:
    return Fernet(get_settings().field_encryption_key.encode())

def encrypt(text: str) -> str:
    return cipher().encrypt(text.encode()).decode()

def decrypt(text: str) -> str:
    return cipher().decrypt(text.encode()).decode()

def new_csrf() -> str:
    random_part = secrets.token_urlsafe(24)
    signature = hmac.new(get_settings().app_secret.encode(), random_part.encode(), hashlib.sha256).hexdigest()
    return random_part + '.' + signature

def valid_csrf(value: str) -> bool:
    try:
        random_part, signature = value.split('.')
        expected = hmac.new(get_settings().app_secret.encode(), random_part.encode(), hashlib.sha256).hexdigest()
        return len(random_part) >= 24 and hmac.compare_digest(expected, signature)
    except (ValueError, AttributeError):
        return False

def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get('gmt_session', '')
    session = db.get(LoginSession, digest(raw)) if raw else None
    user = db.get(User, session.user_id) if session and session.expires_at > utcnow() else None
    if not user or not user.is_active or user.must_change_password:
        raise HTTPException(401, 'Sign in with an activated account.')
    return user

def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != 'admin':
        raise HTTPException(403, 'Administrator access required.')
    return user

def require_trader(user: User = Depends(require_user)) -> User:
    if user.role != 'user':
        raise HTTPException(403, 'Use a customer account for paper trading.')
    return user

def issue_token(db: Session, purpose: str, *, application_id=None, user_id=None, hours=24) -> str:
    # Revocation of old links and creation of the replacement occur in one transaction.
    query = update(OneTimeToken).where(OneTimeToken.purpose == purpose, OneTimeToken.used_at.is_(None))
    if application_id:
        query = query.where(OneTimeToken.application_id == application_id)
    elif user_id:
        query = query.where(OneTimeToken.user_id == user_id)
    else:
        raise ValueError('A link must belong to an application or user.')
    db.execute(query.values(used_at=utcnow()))
    raw = secrets.token_urlsafe(32)
    db.add(OneTimeToken(token_hash=digest(raw), purpose=purpose, application_id=application_id,
                        user_id=user_id, expires_at=utcnow() + timedelta(hours=hours)))
    return raw

def get_token(db: Session, raw: str, purpose: str, lock=False) -> OneTimeToken:
    statement = select(OneTimeToken).where(OneTimeToken.token_hash == digest(raw), OneTimeToken.purpose == purpose)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    token = db.scalar(statement)
    if not token or token.used_at is not None or token.expires_at <= utcnow():
        raise HTTPException(400, 'This link is invalid, expired, or already used. Contact the administrator.')
    return token
