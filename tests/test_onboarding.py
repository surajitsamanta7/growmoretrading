import re
from datetime import timedelta
import pytest
from sqlalchemy import select
from app.db import SessionLocal, utcnow
from app.models import Application, MailJob, OneTimeToken, User
from app.security import decrypt, digest
from app.services.mail import TEST_MAILBOX, dispatch_mail
from tests.conftest import new_client, post

REQUEST = {'full_name':'Demo Applicant','email':'applicant@example.com','phone':'+91 90000 00000',
           'message':'Learning about orders','consent':True}
PROFILE = {'full_name':'Demo Applicant','date_of_birth':'1995-01-01','address':'123 Fictional Street, Example City, 000000',
           'pan_demo_ref':'DEMO-PAN-0000','aadhaar_demo_ref':'DEMO-AADHAAR-0000','consent':True}

def application_id():
    with SessionLocal() as db:
        return db.scalar(select(Application.id).where(Application.email == REQUEST['email']))

def latest_token(subject):
    body = next(x['body'] for x in reversed(TEST_MAILBOX) if subject in x['subject'])
    return re.search(r'#token=([A-Za-z0-9_-]+)',body).group(1), body

@pytest.fixture
def invited(admin):
    applicant = new_client()
    assert post(applicant,'/api/onboarding/requests',REQUEST).status_code == 202
    app_id = application_id()
    assert post(admin,f'/api/admin/applications/{app_id}/invite').status_code == 200
    dispatch_mail()
    token,_ = latest_token('onboarding link')
    yield applicant, app_id, token
    applicant.close()

def test_complete_user_journey(admin, invited):
    applicant, app_id, token = invited
    assert post(applicant,'/api/onboarding/kyc/context',{'token':token}).status_code == 200
    result = post(applicant,'/api/onboarding/kyc',{**PROFILE,'token':token})
    assert result.status_code == 202, result.text
    assert post(applicant,'/api/onboarding/kyc',{**PROFILE,'token':token}).status_code == 400
    detail = admin.get(f'/api/admin/applications/{app_id}').json()
    assert detail['status'] == 'SUBMITTED' and detail['demo_profile']['pan_demo_ref'] == PROFILE['pan_demo_ref']
    with SessionLocal() as db:
        cipher = db.get(Application,app_id).identity_ciphertext
        assert PROFILE['address'] not in cipher
        assert PROFILE['address'] in decrypt(cipher)
        assert db.get(OneTimeToken,digest(token)).used_at is not None
    response = post(admin,f'/api/admin/applications/{app_id}/approve',{'note':'Demo profile reviewed'})
    assert response.status_code == 200, response.text
    login_id = response.json()['login_id']
    assert post(admin,f'/api/admin/applications/{app_id}/approve',{'note':''}).status_code == 409
    dispatch_mail()
    activation, body = latest_token('activate your')
    temporary = re.search(r'Temporary password: (\S+)', body).group(1)
    assert post(applicant,'/api/auth/login',{'identifier':login_id,'password':temporary}).status_code == 403
    payload = {'token':activation,'login_id':login_id,'temporary_password':temporary,'new_password':'My-New-Password-9041'}
    assert post(applicant,'/api/auth/activate',{**payload,'temporary_password':'incorrect'}).status_code == 400
    assert post(applicant,'/api/auth/activate',payload).status_code == 200
    assert post(applicant,'/api/auth/activate',payload).status_code == 400
    assert post(applicant,'/api/auth/login',{'identifier':login_id,'password':payload['new_password']}).status_code == 200
    snapshot = applicant.get('/api/trading/snapshot')
    assert snapshot.status_code == 200 and snapshot.json()['account']['cash'] == '1000000.00'
    assert applicant.get('/api/admin/summary').status_code == 403
    with SessionLocal() as db:
        sent = db.scalars(select(MailJob).where(MailJob.status == 'SENT')).all()
        assert sent and all(x.body_ciphertext is None for x in sent)
        assert db.get(OneTimeToken,digest(activation)).used_at is not None
        assert not db.get(OneTimeToken,activation)

def test_invitation_reissue_revokes_previous_link(admin, invited):
    applicant,app_id,old = invited
    assert post(admin,f'/api/admin/applications/{app_id}/invite').status_code == 200
    dispatch_mail()
    new,_ = latest_token('onboarding link')
    assert old != new
    assert post(applicant,'/api/onboarding/kyc/context',{'token':old}).status_code == 400
    assert post(applicant,'/api/onboarding/kyc/context',{'token':new}).status_code == 200

def test_invitation_expiry(invited):
    applicant,_,token=invited
    with SessionLocal() as db, db.begin():
        db.get(OneTimeToken,digest(token)).expires_at = utcnow() - timedelta(seconds=1)
    assert post(applicant,'/api/onboarding/kyc',{**PROFILE,'token':token}).status_code == 400

def test_reject_revokes_invitation(admin,invited):
    applicant,app_id,token=invited
    assert post(admin,f'/api/admin/applications/{app_id}/reject',{'note':'Demo rejection'}).status_code == 200
    assert post(applicant,'/api/onboarding/kyc/context',{'token':token}).status_code == 400
    assert post(admin,f'/api/admin/applications/{app_id}/approve',{'note':''}).status_code == 409

@pytest.mark.parametrize('change',[{'pan_demo_ref':'ABCDE1234F'},{'aadhaar_demo_ref':'123456789012'},
    {'date_of_birth':'2020-01-01'},{'consent':False}])
def test_real_identity_and_invalid_profile_rejected(invited,change):
    applicant,_,token=invited
    response=post(applicant,'/api/onboarding/kyc',{**PROFILE,'token':token,**change})
    assert response.status_code == 422
    assert 'input' not in str(response.json())

def test_duplicate_application_is_generic_and_does_not_overwrite(client):
    first=post(client,'/api/onboarding/requests',REQUEST)
    second=post(client,'/api/onboarding/requests',{**REQUEST,'full_name':'Attacker replacement'})
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    with SessionLocal() as db:
        assert db.scalar(select(Application)).full_name == REQUEST['full_name']

def test_cannot_approve_before_submission(admin,invited):
    _,app_id,_=invited
    assert post(admin,f'/api/admin/applications/{app_id}/approve',{'note':''}).status_code == 409

def test_activation_reissue_replaces_password_and_link(admin,invited):
    applicant,app_id,token=invited
    assert post(applicant,'/api/onboarding/kyc',{**PROFILE,'token':token}).status_code == 202
    assert post(admin,f'/api/admin/applications/{app_id}/approve',{'note':''}).status_code == 200
    dispatch_mail()
    old,old_body=latest_token('activate your')
    assert post(admin,f'/api/admin/applications/{app_id}/reissue-activation').status_code == 200
    dispatch_mail()
    new,new_body=latest_token('activate your')
    assert old!=new and old_body!=new_body
    assert post(applicant,'/api/auth/activation/context',{'token':old}).status_code == 400
    assert post(applicant,'/api/auth/activation/context',{'token':new}).status_code == 200
