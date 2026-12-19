import asyncio
import hmac
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from app.api import admin, auth, onboarding, trading
from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import LoginSession, User
from app.rate_limit import limit, redis_client
from app.security import digest, valid_csrf
from app.services.trading import snapshot
from app.worker import run

s = get_settings()
log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent

@asynccontextmanager
async def lifespan(app: FastAPI):
    stop, thread = threading.Event(), None
    if s.run_inline_worker:
        thread = threading.Thread(target=run, args=(stop,), daemon=True, name='demo-worker')
        thread.start()
    yield
    stop.set()
    if thread:
        await asyncio.to_thread(thread.join, 5)

app = FastAPI(title='growmoretrading - Paper Order Management System', version='1.0.0',
              description='Educational paper trading only. No real orders, real KYC or investment advice.',
              lifespan=lifespan, docs_url='/docs' if s.app_env != 'production' else None,
              redoc_url=None, openapi_url='/openapi.json' if s.app_env != 'production' else None)

class BodyLimitMiddleware:
    def __init__(self, app, maximum=65536):
        self.app, self.maximum = app, maximum
    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in ('POST', 'PUT', 'PATCH', 'DELETE'):
            return await self.app(scope, receive, send)
        chunks, total = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            chunk = message.get('body', b'')
            total += len(chunk)
            if total > self.maximum:
                return await JSONResponse({'detail': 'Request body is too large.'}, status_code=413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get('more_body', False):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}
            return await receive()
        await self.app(scope, replay, send)

app.add_middleware(BodyLimitMiddleware)

@app.middleware('http')
async def security_headers(request: Request, call_next):
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        origin = request.headers.get('origin')
        cookie, header = request.cookies.get('gmt_csrf', ''), request.headers.get('x-csrf-token', '')
        if (origin and origin != s.public_base_url) or not cookie or not hmac.compare_digest(cookie, header) or not valid_csrf(header):
            return JSONResponse({'detail': 'CSRF check failed. Reload the page and try again.'}, status_code=403)
        if 'application/json' not in request.headers.get('content-type', ''):
            return JSONResponse({'detail': 'Use application/json.'}, status_code=415)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    response.headers['Cache-Control'] = 'no-store' if not request.url.path.startswith('/static/') else 'public, max-age=3600'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if request.url.path == '/docs' and s.app_env != 'production':
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' https://fastapi.tiangolo.com; frame-ancestors 'none'"
    if s.app_env == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo passwords or identity input in validation responses.
    errors = [{'loc': list(e['loc']), 'msg': e['msg'], 'type': e['type']} for e in exc.errors()]
    return JSONResponse({'detail': errors}, status_code=422)

for router in (auth.router, onboarding.router, admin.router, trading.router):
    app.include_router(router)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
templates = Jinja2Templates(directory=ROOT / 'templates')

@app.get('/health/live', include_in_schema=False)
def health_live():
    return {'status': 'ok', 'paper_only': True}

@app.get('/health/ready', include_in_schema=False)
def health_ready():
    try:
        with SessionLocal() as db:
            db.execute(text('SELECT 1'))
        cache = redis_client()
        if cache:
            cache.ping()
    except Exception:
        raise HTTPException(503, 'A required database or cache service is unavailable.')
    return {'status': 'ready', 'event_bus': s.event_bus, 'market_data': s.market_data_provider}

PAGES = {'/': ('index', 'A clearer way to learn the markets'), '/login': ('login', 'Welcome back'),
         '/kyc': ('kyc', 'Complete your demo profile'), '/activate': ('activate', 'Activate your account'),
         '/reset-password': ('reset-password', 'Reset your password'), '/app': ('dashboard', 'Trading workspace'),
         '/admin': ('admin', 'Operations console')}

def page_handler(page, title):
    async def handler(request: Request):
        return templates.TemplateResponse(request=request, name=page + '.html',
             context={'page': page, 'title': title, 'ai_provider': s.ai_provider, 'market_provider': s.market_data_provider})
    return handler

for path, (page, title) in PAGES.items():
    app.add_api_route(path, page_handler(page, title), methods=['GET'], include_in_schema=False)

def authenticated_snapshot(raw: str):
    with SessionLocal() as db:
        session = db.get(LoginSession, digest(raw))
        user = db.get(User, session.user_id) if session and session.expires_at > utcnow() else None
        if not user or not user.is_active or user.must_change_password or user.role != 'user':
            return None
        return snapshot(db, user.id)

@app.websocket('/ws/trading')
async def websocket_trading(websocket: WebSocket):
    if websocket.headers.get('origin') != s.public_base_url:
        return await websocket.close(code=1008)
    try:
        limit('websocket:' + (websocket.client.host if websocket.client else 'unknown'), 20)
    except HTTPException:
        return await websocket.close(code=1008)
    raw = websocket.cookies.get('gmt_session', '')
    if not raw:
        return await websocket.close(code=1008)
    first = await asyncio.to_thread(authenticated_snapshot, raw)
    if first is None:
        return await websocket.close(code=1008)
    await websocket.accept()
    try:
        await websocket.send_json(first)
        while True:
            await asyncio.sleep(3)
            data = await asyncio.to_thread(authenticated_snapshot, raw)
            if data is None:
                await websocket.close(code=1008)
                return
            await websocket.send_json(data)
    except (WebSocketDisconnect, RuntimeError):
        pass
    except Exception as exc:
        log.warning('WebSocket ended: %s', type(exc).__name__)
        try:
            await websocket.close(code=1011)
        except RuntimeError:
            pass
