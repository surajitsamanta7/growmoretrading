from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Application, User
from app.rate_limit import ip_key, limit
from app.schemas import ApplicationIn, KYCIn, TokenIn
from app.security import get_token
from app.services.events import emit
from app.services.mail import queue_mail
from app.services.onboarding import submit_kyc

router = APIRouter(prefix='/api/onboarding', tags=['onboarding'])

@router.post('/requests', status_code=202)
def request_access(data: ApplicationIn, request: Request, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    limit('request-ip:' + ip_key(request), 10, 3600)
    limit('request-email:' + email, 3, 3600)
    existing = db.scalar(select(Application.id).where(Application.email == email))
    existing_user = db.scalar(select(User.id).where(User.email == email))
    if not existing and not existing_user:
        item = Application(full_name=data.full_name, email=email, phone=data.phone, message=data.message)
        db.add(item)
        try:
            db.flush()
            queue_mail(db, email, 'Growmoretrading: request received',
                       'We received your request for a paper-trading demo account. An administrator will review it and email your onboarding link. Do not send real identity documents.')
            emit(db, 'application.requested', item.id, {})
            db.commit()
        except IntegrityError:
            db.rollback()  # Concurrent duplicate requests get the same generic response.
    return {'message': 'Thank you. If this is a new request, the administrator will review it and email you.'}

@router.post('/kyc/context')
def kyc_context(data: TokenIn, request: Request, db: Session = Depends(get_db)):
    limit('kyc-context:' + ip_key(request), 30)
    token = get_token(db, data.token, 'KYC')
    application = db.get(Application, token.application_id)
    return {'name': application.full_name, 'email': application.email, 'mode': 'DEMO_ONLY'}

@router.post('/kyc', status_code=202)
def kyc_submit(data: KYCIn, request: Request, db: Session = Depends(get_db)):
    limit('kyc-submit:' + ip_key(request), 10, 300)
    submit_kyc(db, data)
    db.commit()
    return {'message': 'Demo profile submitted. Wait for the administrator approval email.'}
