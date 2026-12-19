import json
import secrets
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select, update, delete
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import utcnow
from app.models import Account, Application, LoginSession, OneTimeToken, User
from app.schemas import KYCIn
from app.security import encrypt, get_token, hash_password, issue_token
from app.services.events import emit
from app.services.mail import queue_mail

def application_lock(db: Session, application_id: str) -> Application:
    application = db.scalar(select(Application).where(Application.id == application_id).with_for_update())
    if not application:
        raise HTTPException(404, 'Application not found.')
    return application

def invite(db: Session, application: Application, actor_id: str) -> None:
    if application.status not in ('REQUESTED', 'INVITED'):
        raise HTTPException(409, 'Only requested or invited applications can receive a KYC invitation.')
    raw = issue_token(db, 'KYC', application_id=application.id, hours=48)
    application.status = 'INVITED'
    link = get_settings().public_base_url + '/kyc#token=' + raw
    queue_mail(db, application.email, 'Growmoretrading: your demo onboarding link',
               f'Hello {application.full_name},\n\nYour request has been reviewed. Complete your DEMO profile using this one-use link within 48 hours:\n\n{link}\n\nUse fictional information only. Do not submit real Aadhaar, PAN, bank details, or documents. This is a paper-trading demonstration.\n\nGrowmoretrading')
    emit(db, 'application.invited', application.id, {'actor_id': actor_id})

def submit_kyc(db: Session, data: KYCIn) -> None:
    candidate = get_token(db, data.token, 'KYC')
    application = application_lock(db, candidate.application_id)
    token = get_token(db, data.token, 'KYC', lock=True)
    if application.status != 'INVITED':
        raise HTTPException(409, 'This application is not awaiting a profile submission.')
    profile = data.model_dump(mode='json', exclude={'token'})
    application.identity_ciphertext = encrypt(json.dumps(profile))
    application.status, token.used_at = 'SUBMITTED', utcnow()
    queue_mail(db, application.email, 'Growmoretrading: demo profile received',
               'Your demo profile has been submitted for manual administrator review. This is not real KYC verification. We will email you after review.')
    emit(db, 'application.profile_submitted', application.id, {'mode': 'DEMO_ONLY'})

def issue_activation(db: Session, user: User) -> None:
    temporary = 'Tmp-' + secrets.token_urlsafe(18) + '9aA'
    user.password_hash, user.must_change_password = hash_password(temporary), True
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    raw = issue_token(db, 'ACTIVATION', user_id=user.id, hours=24)
    link = get_settings().public_base_url + '/activate#token=' + raw
    queue_mail(db, user.email, 'Growmoretrading: activate your paper-trading account',
               f'Hello {user.full_name},\n\nYour DEMO profile was approved.\n\nUser ID: {user.login_id}\nTemporary password: {temporary}\n\nOne-use activation link (expires in 24 hours):\n{link}\n\nOpen the link and replace the temporary password before signing in. The temporary password cannot be used for normal login.\n\nPaper trading only. No real money or securities are involved. Never forward this email.')

def approve(db: Session, application: Application, actor_id: str, note: str) -> User:
    if application.status != 'SUBMITTED' or not application.identity_ciphertext:
        raise HTTPException(409, 'Only a submitted demo profile can be approved.')
    user = User(login_id='GMT' + secrets.token_hex(5).upper(), email=application.email,
                full_name=application.full_name, password_hash='pending', role='user',
                application_id=application.id, must_change_password=True, is_active=True)
    db.add(user)
    db.flush()
    db.add(Account(user_id=user.id, cash=Decimal(get_settings().initial_paper_cash)))
    issue_activation(db, user)
    application.status, application.review_note = 'APPROVED', note
    emit(db, 'application.approved', application.id, {'actor_id': actor_id, 'user_id': user.id, 'mode': 'DEMO_ONLY'})
    return user

def reject(db: Session, application: Application, actor_id: str, note: str) -> None:
    if application.status not in ('REQUESTED', 'INVITED', 'SUBMITTED'):
        raise HTTPException(409, 'This application cannot be rejected in its current state.')
    application.status, application.review_note = 'REJECTED', note
    db.execute(update(OneTimeToken).where(OneTimeToken.application_id == application.id,
                                         OneTimeToken.used_at.is_(None)).values(used_at=utcnow()))
    queue_mail(db, application.email, 'Growmoretrading: application update',
               'Your demo application was not approved.\n\nAdministrator note: ' + (note or 'Please contact the administrator.'))
    emit(db, 'application.rejected', application.id, {'actor_id': actor_id})
