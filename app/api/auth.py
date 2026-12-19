from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import LoginSession, User
from app.rate_limit import ip_key, limit
from app.schemas import ActivateIn, LoginIn, ResetPasswordIn, ResetRequestIn, TokenIn
from app.security import (DUMMY_HASH, digest, get_token, hash_password, issue_token, new_csrf,
                          require_user, verify_password)
from app.services.events import emit
from app.services.mail import queue_mail
import secrets

router = APIRouter(prefix='/api/auth', tags=['authentication'])

def set_csrf(response: Response) -> str:
    token = new_csrf()
    response.set_cookie('gmt_csrf', token, secure=get_settings().secure_cookies,
                        httponly=False, samesite='strict', max_age=43200, path='/')
    return token

def user_view(user: User) -> dict:
    return {'id': user.id, 'login_id': user.login_id, 'name': user.full_name, 'role': user.role}

@router.get('/csrf')
def csrf(response: Response):
    return {'csrf_token': set_csrf(response)}

@router.post('/login')
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    identifier = data.identifier.strip().lower()
    limit('login-ip:' + ip_key(request), 30, 300)
    limit('login-account:' + identifier, 8, 300)
    user = db.scalar(select(User).where(or_(User.email == identifier, User.login_id == data.identifier.strip().upper())))
    valid = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.is_active:
        raise HTTPException(401, 'Invalid credentials.')
    if user.must_change_password:
        raise HTTPException(403, 'Use your activation email to replace the temporary password first.')
    previous = request.cookies.get('gmt_session')
    if previous:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(previous)))
    raw = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(raw), user_id=user.id,
                        expires_at=utcnow() + timedelta(hours=get_settings().session_hours)))
    emit(db, 'user.signed_in', user.id, {'role': user.role})
    db.commit()
    response.set_cookie('gmt_session', raw, secure=get_settings().secure_cookies, httponly=True,
                        samesite='lax', max_age=get_settings().session_hours * 3600, path='/')
    return {'user': user_view(user), 'csrf_token': set_csrf(response)}

@router.get('/me')
def me(user: User = Depends(require_user)):
    return user_view(user)

@router.post('/logout')
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get('gmt_session')
    if raw:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(raw)))
        db.commit()
    response.delete_cookie('gmt_session', path='/', secure=get_settings().secure_cookies, httponly=True, samesite='lax')
    return {'message': 'Signed out.', 'csrf_token': set_csrf(response)}

@router.post('/activation/context')
def activation_context(data: TokenIn, request: Request, db: Session = Depends(get_db)):
    limit('activation-context:' + ip_key(request), 30)
    token = get_token(db, data.token, 'ACTIVATION')
    user = db.get(User, token.user_id)
    if not user or not user.must_change_password or not user.is_active:
        raise HTTPException(400, 'This activation link is no longer valid.')
    return {'login_id': user.login_id, 'name': user.full_name}

@router.post('/activate')
def activate(data: ActivateIn, request: Request, db: Session = Depends(get_db)):
    limit('activate:' + ip_key(request), 10, 300)
    candidate = get_token(db, data.token, 'ACTIVATION')
    user = db.scalar(select(User).where(User.id == candidate.user_id).with_for_update())
    token = get_token(db, data.token, 'ACTIVATION', lock=True)
    if not user or not user.is_active or not user.must_change_password or user.login_id != data.login_id:
        raise HTTPException(400, 'Activation details do not match.')
    if not verify_password(data.temporary_password, user.password_hash):
        raise HTTPException(400, 'Activation details do not match.')
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(422, 'Your new password must differ from the temporary password.')
    user.password_hash, user.must_change_password, token.used_at = hash_password(data.new_password), False, utcnow()
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    emit(db, 'user.activated', user.id, {'mode': 'PAPER_ONLY'})
    db.commit()
    return {'message': 'Password changed. You can now sign in with your user ID and new password.'}

@router.post('/password-reset/request', status_code=202)
def reset_request(data: ResetRequestIn, request: Request, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    limit('reset-ip:' + ip_key(request), 8, 600)
    limit('reset-email:' + email, 3, 3600)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if user and user.is_active and not user.must_change_password:
        raw = issue_token(db, 'PASSWORD_RESET', user_id=user.id, hours=0.5)
        queue_mail(db, user.email, 'Growmoretrading: reset your password',
                   'Use this one-use link within 30 minutes to reset your password:\n\n' +
                   get_settings().public_base_url + '/reset-password#token=' + raw +
                   '\n\nIgnore this email if you did not request it.')
        db.commit()
    return {'message': 'If an activated account matches this email, a reset link will be sent.'}

@router.post('/password-reset/complete')
def reset_complete(data: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    limit('reset-complete:' + ip_key(request), 10, 300)
    candidate = get_token(db, data.token, 'PASSWORD_RESET')
    user = db.scalar(select(User).where(User.id == candidate.user_id).with_for_update())
    token = get_token(db, data.token, 'PASSWORD_RESET', lock=True)
    if not user or not user.is_active or user.must_change_password:
        raise HTTPException(400, 'Reset link is invalid.')
    user.password_hash, token.used_at = hash_password(data.new_password), utcnow()
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    emit(db, 'user.password_reset', user.id, {})
    db.commit()
    return {'message': 'Password reset. Sign in with your new password.'}
