import re
from datetime import timedelta
import pytest
from sqlalchemy import select
from app.db import SessionLocal, utcnow
from app.models import LoginSession, User
from app.services.mail import TEST_MAILBOX, dispatch_mail
from tests.conftest import PASSWORD, new_client, post

@pytest.mark.parametrize('path',['/api/auth/me','/api/trading/snapshot','/api/orders','/api/admin/summary'])
def test_authentication_required(client,path):
    assert client.get(path).status_code == 401

def test_admin_cannot_trade(admin):
    assert admin.get('/api/trading/snapshot').status_code == 403

def test_trader_cannot_admin(trader):
    assert trader.get('/api/admin/applications').status_code == 403
    assert post(trader,'/api/admin/applications/fake/invite').status_code == 403

def test_csrf_is_required(client):
    assert client.post('/api/auth/login',json={'identifier':'ADMIN','password':'x'}).status_code == 403

def test_cross_origin_writes_rejected(client):
    response=post(client,'/api/auth/logout',headers={'Origin':'https://attacker.example'})
    assert response.status_code == 403

def test_wrong_password_and_login_throttle(client):
    for _ in range(8):
        assert post(client,'/api/auth/login',{'identifier':'missing@example.com','password':'bad'}).status_code == 401
    assert post(client,'/api/auth/login',{'identifier':'missing@example.com','password':'bad'}).status_code == 429

def test_session_cookie_and_security_headers(client):
    result=post(client,'/api/auth/login',{'identifier':'ADMIN','password':'TestOnly-Administrator-8472'})
    assert result.status_code == 200
    cookies=result.headers.get_list('set-cookie')
    assert any('gmt_session=' in c and 'HttpOnly' in c and 'SameSite=lax' in c for c in cookies)
    response=client.get('/')
    assert response.headers['referrer-policy']=='no-referrer'
    assert response.headers['x-content-type-options']=='nosniff'
    assert "frame-ancestors 'none'" in response.headers['content-security-policy']

def test_logout_revokes_old_cookie(trader):
    old=trader.cookies.get('gmt_session')
    assert post(trader,'/api/auth/logout').status_code == 200
    outsider=new_client()
    outsider.cookies.set('gmt_session',old)
    assert outsider.get('/api/auth/me').status_code == 401
    outsider.close()

def test_expired_session_rejected(trader):
    with SessionLocal() as db,db.begin():
        session=db.scalar(select(LoginSession).where(LoginSession.user_id==trader.user_id))
        session.expires_at=utcnow()-timedelta(seconds=1)
    assert trader.get('/api/auth/me').status_code == 401

def test_password_reset_revokes_all_sessions_and_is_single_use(trader):
    raw_session=trader.cookies.get('gmt_session')
    outsider=new_client()
    response=post(outsider,'/api/auth/password-reset/request',{'email':'trader@example.com'})
    assert response.status_code==202
    dispatch_mail()
    body=next(x['body'] for x in TEST_MAILBOX if 'reset your password' in x['subject'])
    token=re.search(r'#token=(\S+)',body).group(1)
    assert post(outsider,'/api/auth/password-reset/complete',{'token':token,'new_password':'Replaced-Secure-Password-99'}).status_code == 200
    assert trader.get('/api/auth/me').status_code==401
    assert post(outsider,'/api/auth/password-reset/complete',{'token':token,'new_password':'Replaced-Secure-Password-99'}).status_code==400
    assert post(outsider,'/api/auth/login',{'identifier':'GMTTEST0001','password':PASSWORD}).status_code==401
    assert post(outsider,'/api/auth/login',{'identifier':'GMTTEST0001','password':'Replaced-Secure-Password-99'}).status_code==200
    outsider.close()

def test_unknown_reset_does_not_enumerate_accounts(client):
    response=post(client,'/api/auth/password-reset/request',{'email':'nobody@example.com'})
    assert response.status_code==202 and 'If an activated account' in response.json()['message']
    assert dispatch_mail()==0

def test_request_size_limited(client):
    response=client.post('/api/auth/logout',content=b'X'*70000,headers={'Content-Type':'application/json','X-CSRF-Token':client.cookies.get('gmt_csrf')})
    assert response.status_code==413

def test_html_pages_render_and_script_files_exist(client):
    for path in ['/','/login','/kyc','/activate','/reset-password','/app','/admin']:
        response=client.get(path)
        assert response.status_code==200 and 'growmoretrading' in response.text
        for script in re.findall(r'<script src="([^"]+)"',response.text):
            assert client.get(script).status_code==200

def test_websocket_rejects_untrusted_origin(trader):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with trader.websocket_connect('ws://localhost:8000/ws/trading',headers={'origin':'https://attacker.example'}):
            pass

def test_websocket_requires_login(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect('ws://localhost:8000/ws/trading',headers={'origin':'http://localhost:8000'}):
            pass

def test_websocket_delivers_authenticated_snapshot(trader,prices):
    with trader.websocket_connect('ws://localhost:8000/ws/trading',headers={'origin':'http://localhost:8000'}) as ws:
        data=ws.receive_json()
        assert data['paper_only'] and len(data['instruments'])==9
