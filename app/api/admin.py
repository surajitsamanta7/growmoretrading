import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import get_db, iso, utcnow
from app.models import Activity, Application, MailJob, Order, OutboxEvent, User
from app.schemas import ReviewIn
from app.security import decrypt, require_admin
from app.services.events import emit
from app.services.onboarding import application_lock, approve, invite, issue_activation, reject

router = APIRouter(prefix='/api/admin', tags=['administration'], dependencies=[Depends(require_admin)])

def application_view(item: Application) -> dict:
    return {'id': item.id, 'full_name': item.full_name, 'email': item.email, 'phone': item.phone,
            'message': item.message, 'status': item.status, 'review_note': item.review_note, 'created_at': iso(item.created_at)}

@router.get('/summary')
def summary(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Application.status, func.count()).group_by(Application.status)).all())
    return {'applications': counts, 'users': db.scalar(select(func.count()).select_from(User).where(User.role == 'user')),
            'orders': db.scalar(select(func.count()).select_from(Order)), 'event_bus': get_settings().event_bus,
            'pending_events': db.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.published_at.is_(None))),
            'failed_mail': db.scalar(select(func.count()).select_from(MailJob).where(MailJob.status == 'FAILED'))}

@router.get('/applications')
def applications(status: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db: Session = Depends(get_db)):
    query = select(Application)
    if status:
        query = query.where(Application.status == status)
    rows = db.scalars(query.order_by(Application.created_at.desc()).offset(offset).limit(limit)).all()
    return {'items': [application_view(x) for x in rows], 'offset': offset, 'limit': limit}

@router.get('/applications/{application_id}')
def application_details(application_id: str, db: Session = Depends(get_db)):
    item = db.get(Application, application_id)
    if not item:
        raise HTTPException(404, 'Application not found.')
    result = application_view(item)
    result['demo_profile'] = json.loads(decrypt(item.identity_ciphertext)) if item.identity_ciphertext else None
    user = db.scalar(select(User).where(User.application_id == item.id))
    result['activation_pending'] = bool(user and user.must_change_password)
    return result

@router.post('/applications/{application_id}/invite')
def send_invite(application_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = application_lock(db, application_id)
    invite(db, item, admin.id)
    db.commit()
    return {'message': 'Invitation queued for email delivery. Any previous invitation is revoked.'}

@router.post('/applications/{application_id}/approve')
def approve_application(application_id: str, data: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = application_lock(db, application_id)
    user = approve(db, item, admin.id, data.note)
    db.commit()
    return {'message': 'Demo account approved. Activation email queued.', 'login_id': user.login_id}

@router.post('/applications/{application_id}/reject')
def reject_application(application_id: str, data: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = application_lock(db, application_id)
    reject(db, item, admin.id, data.note)
    db.commit()
    return {'message': 'Application rejected. Notification queued.'}

@router.post('/applications/{application_id}/reissue-activation')
def reissue_activation(application_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    application_lock(db, application_id)
    user = db.scalar(select(User).where(User.application_id == application_id).with_for_update())
    if not user or not user.must_change_password:
        raise HTTPException(409, 'There is no pending activation for this application.')
    issue_activation(db, user)
    emit(db, 'user.activation_reissued', user.id, {'actor_id': admin.id})
    db.commit()
    return {'message': 'New activation email queued. Previous links and temporary passwords are invalid.'}

@router.get('/activity')
def activity(db: Session = Depends(get_db)):
    rows = db.scalars(select(Activity).order_by(Activity.created_at.desc()).limit(100)).all()
    return {'items': [{'id': x.event_id, 'type': x.event_type, 'aggregate_id': x.aggregate_id,
                       'created_at': iso(x.created_at)} for x in rows]}

@router.get('/mail')
def mail_jobs(db: Session = Depends(get_db)):
    rows = db.scalars(select(MailJob).order_by(MailJob.created_at.desc()).limit(100)).all()
    return {'items': [{'id': x.id, 'recipient': x.recipient, 'subject': x.subject, 'status': x.status,
                       'attempts': x.attempts, 'last_error': x.last_error, 'created_at': iso(x.created_at)} for x in rows]}

@router.post('/mail/{job_id}/retry')
def retry_mail(job_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    job = db.scalar(select(MailJob).where(MailJob.id == job_id).with_for_update())
    if not job or job.status != 'FAILED' or not job.body_ciphertext:
        raise HTTPException(409, 'Only failed, unexpired messages can be retried. Otherwise issue a new link.')
    job.status, job.attempts, job.next_attempt_at = 'PENDING', 0, utcnow()
    emit(db, 'mail.retry_requested', job.id, {'actor_id': admin.id})
    db.commit()
    return {'message': 'Email retry queued. If its link is expired, issue a new invitation or activation instead.'}
