# API guide

Default local origin: `http://localhost:8000`. All data-changing requests are JSON and require the CSRF cookie/header pair. Authenticated endpoints additionally require the HttpOnly session cookie. This is a cookie-session API, not a JWT bearer-token API.

Development-only interactive documentation is at `/docs` and the schema at `/openapi.json`. Production disables both. The interactive UI's automatically generated requests do not automatically know the custom CSRF flow; the Python example below is the dependable way to exercise writes programmatically.

## Authentication from Python

Install `httpx` in your development environment. This example requires a **previously activated customer account**, not ADMIN. Never put a password or session cookie into a committed script.

```python
import getpass
import uuid
import httpx

base_url = 'http://localhost:8000'
identifier = input('Activated customer user ID: ').strip()
password = getpass.getpass('Password: ')

with httpx.Client(base_url=base_url, timeout=20.0) as client:
    response = client.get('/api/auth/csrf')
    response.raise_for_status()

    def post(path: str, payload: dict, *, order_key: str | None = None) -> dict:
        headers = {
            'X-CSRF-Token': client.cookies.get('gmt_csrf', ''),
            'Origin': base_url,
        }
        if order_key is not None:
            headers['Idempotency-Key'] = order_key
        result = client.post(path, json=payload, headers=headers)
        if result.is_error:
            raise RuntimeError(f'{result.status_code}: {result.json()}')
        return result.json()

    post('/api/auth/login', {'identifier': identifier, 'password': password})
    # Login rotated the CSRF cookie. post() reads the current value each time.
    snapshot = client.get('/api/trading/snapshot')
    snapshot.raise_for_status()
    print(snapshot.json()['account'])

    key = str(uuid.uuid4())
    order = {'symbol': 'RELIANCE', 'side': 'BUY', 'order_type': 'MARKET', 'quantity': 1}
    created = post('/api/orders', order, order_key=key)
    print(created)
    replay = post('/api/orders', order, order_key=key)
    assert replay['replayed'] is True  # No second order or debit.

    post('/api/auth/logout', {})
```

On a network timeout, retry the **same payload with the same key**. Do not generate a new key until you intend a distinct order. A key must contain 16-64 letters, digits, underscores or hyphens; a UUID string meets that requirement.

## Public and onboarding endpoints

| Method / path | Purpose |
| --- | --- |
| `GET /health/live` | Process responds; does not prove dependencies work |
| `GET /health/ready` | Database and configured Redis readiness; reports mode |
| `GET /api/auth/csrf` | Initialize/refresh CSRF cookie |
| `POST /api/onboarding/requests` | Request access; fields `full_name,email,phone,message,consent:true`; returns generic 202 |
| `POST /api/onboarding/kyc/context` | Validate invitation token and return invitation context |
| `POST /api/onboarding/kyc` | Submit fictional profile with token, name, DOB, address, the two fixed dummy references and consent |
| `POST /api/auth/activation/context` | Validate activation token and return login ID/name |
| `POST /api/auth/activate` | Token + login ID + temporary password + new password |
| `POST /api/auth/login` | User ID/email and password; issues session and rotates CSRF |
| `GET /api/auth/me` | Authenticated user's ID, login ID, display name and role |
| `POST /api/auth/logout` | Revoke current session; rotate CSRF |
| `POST /api/auth/password-reset/request` | Registered email; generic 202 response |
| `POST /api/auth/password-reset/complete` | One-use reset token + new password |

All POSTs, including public onboarding and token-context requests, require CSRF initialization. Unknown JSON fields are rejected. Validation responses do not echo the submitted password or identity data.

Example profile body:

```json
{
  "token": "COPY_THE_RANDOM_TOKEN_FROM_YOUR_LATEST_INVITATION",
  "full_name": "Demo Applicant",
  "date_of_birth": "1995-01-01",
  "address": "123 Example Street, Fictional City, Fictional State",
  "pan_demo_ref": "DEMO-PAN-0000",
  "aadhaar_demo_ref": "DEMO-AADHAAR-0000",
  "consent": true
}
```

## Administrator endpoints

All require an administrator session. An ordinary customer receives 403.

| Method / path | Purpose |
| --- | --- |
| `GET /api/admin/summary` | Counts, event mode, pending events, failed email count |
| `GET /api/admin/applications?status=&offset=0&limit=100` | Filtered list; limit at most 200 |
| `GET /api/admin/applications/{id}` | Full request and decrypted fictional profile |
| `POST /api/admin/applications/{id}/invite` | Queue/reissue invitation; body `{}` |
| `POST /api/admin/applications/{id}/approve` | Approve submitted demo profile; body `{"note":"..."}` |
| `POST /api/admin/applications/{id}/reject` | Reject pending request; note is included in email |
| `POST /api/admin/applications/{id}/reissue-activation` | New token/password for account awaiting activation |
| `GET /api/admin/mail` | Recent job metadata, never body or temporary password |
| `POST /api/admin/mail/{id}/retry` | Retry retained FAILED mail job |
| `GET /api/admin/activity` | Latest 100 projected activity events |

Invitation, approval and rejection return after durable queueing, not after the recipient receives an email. Check the worker/provider separately.

## Trader endpoints

All require an active customer who has completed mandatory password replacement. ADMIN is not a trader.

| Method / path | Purpose |
| --- | --- |
| `GET /api/trading/snapshot` | Account, holdings, instrument quotes, latest 200 orders, latest 100 settlements |
| `GET /api/orders?offset=0&limit=100` | Owned orders only; maximum page size 200 |
| `POST /api/orders` | Place paper MARKET/LIMIT or BOOK draft; requires Idempotency-Key |
| `POST /api/orders/{id}/cancel` | Cancel owned OPEN/BOOKED order; body `{}` |
| `POST /api/orders/{id}/activate` | Activate owned BOOKED order; body `{}` |
| `GET /api/orders-export.csv` | Latest 10,000 owned orders as CSV |
| `POST /api/ai/explain` | Fixed educational topic; optional model provider |
| `WS /ws/trading` | Session cookie + exact trusted Origin; snapshots every three seconds |

Example limit body:

```json
{"symbol":"RELIANCE","side":"BUY","order_type":"LIMIT","quantity":2,"limit_price":"2400.00"}
```

MARKET requires `limit_price` to be omitted or null. LIMIT requires it. BOOK accepts an optional limit. Quantity is an integer from 1 to 100,000, subject to cash/holding and instrument checks. Prices must be finite positive decimals with at most two decimal places. Only configured, paper-tradable INR equities execute.

AI topics: `market-order`, `limit-order`, `book-order`, `holdings`, `settlement`, `platform`. There is deliberately no arbitrary prompt field, portfolio upload, trading tool invocation, or order placement through AI.

## Common response meanings

`200/201`: completed or idempotently replayed operation. `202`: generic request accepted/queued response. `400`: invalid/used/expired token or activation mismatch. `401`: missing/expired session or invalid login. `403`: wrong role, CSRF/origin failure, or mandatory activation pending. `404`: unknown or not-owned resource. `409`: conflicting idempotency key, stale/delayed execution quote, or invalid state transition. `413`: request body over 64 KB. `415`: wrong write content type. `422`: schema validation, unsupported instrument, insufficient cash/shares, or password policy. `429`: request/daily-AI quota. `503`: required provider or dependency unavailable.

Decimal financial values are JSON strings. Timestamps emitted by the application use UTC with `Z`; the browser formats them locally. Treat errors as errors, not filled orders, and preserve idempotency keys across uncertain network outcomes.
