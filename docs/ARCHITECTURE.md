# Architecture and domain behavior

## Design boundary

A single FastAPI application owns business transactions. PostgreSQL is authoritative for applications, users, sessions, paper accounts, positions, orders, settlements, events and email jobs. Redis is a disposable optimization for quotes and throttling. Kafka carries committed activity events; it is not the cash ledger or the exchange matching engine.

The browser is same-origin Jinja HTML plus vanilla JavaScript. No Node build, CDN frontend package, or separately hosted frontend is required. The development Swagger page alone uses its usual CDN assets. Production disables it.

## Processes and deployment modes

| Process | Full local stack | Hosted/lite demo |
| --- | --- | --- |
| API | FastAPI, one Uvicorn worker | Same |
| Worker | Separate `python -m app.worker` | One daemon thread inside API |
| Event transport | PostgreSQL outbox -> Kafka | PostgreSQL outbox -> activity projection |
| Consumer | Separate `python -m app.consumer` | Not needed |
| Redis | Actual Redis container | Local lite container, optional hosted service, or single-process fallback |
| Email | SMTP to local Mailpit | HTTPS Resend adapter |
| Database | Actual PostgreSQL container | External PostgreSQL |

SQLite is a **test/preview backend only**. It does not implement the PostgreSQL row-lock guarantees on which concurrent order correctness relies. Production configuration refuses it.

## Application states

```text
REQUESTED --admin invite--> INVITED --one-use submission--> SUBMITTED
    |                         |                              |
    +-------------------------+------admin reject------------+--> REJECTED
                                                            |
                                                       admin approve
                                                            v
                                                         APPROVED
                                                            |
                                              user must_change_password=true
                                                            |
                                             one-use link + temporary password
                                                            v
                                              activated customer, normal login
```

Invitations can be reissued in REQUESTED/INVITED; old tokens are invalidated. Approvals require a submitted fictional profile. Reissuing pending activation changes both the token and temporary password. Activated accounts cannot be reactivated through that admin action. Rejected applications cannot be reopened through the current interface.

Public requests return a generic message even for an existing email. The application has a unique email constraint. Password-reset requests also use a generic response to reduce account enumeration.

## Authentication and tokens

Passwords are Argon2 hashes. Ordinary login creates a high-entropy cookie token; only its SHA-256 digest is stored in `login_sessions`. The cookie is HttpOnly and SameSite=Lax, with Secure required in production. Sessions are revocable and default to 12 hours, without sliding renewal. Logout revokes that session. Password reset/activation revoke all sessions for that user.

Signed double-submit CSRF tokens are required on state-changing API requests. The CSRF cookie is deliberately readable by JavaScript; the session cookie is not. Origin checks are also enforced when the Origin header is supplied. Browser requests use the current token after login/logout rotation.

KYC/activation/reset tokens are high-entropy random secrets stored only as digests. Expirations are 48 hours, 24 hours and 30 minutes respectively. Links place secrets in URL fragments, not query strings. Browser JavaScript reads and removes the fragment, then submits the token in a protected JSON request. A fragment is still a bearer secret: anyone with the email/link can attempt to use it.

One-use state transitions revalidate tokens after acquiring database locks, so a token cannot legitimately complete twice on PostgreSQL. Email ownership is represented by possession of the emailed link; this is not independent identity verification or MFA.

## Order lifecycle

```text
MARKET -> FILLED (or transaction rejected/rolled back)
LIMIT  -> FILLED immediately when marketable
       -> OPEN -> FILLED when worker later observes a qualifying price
               -> CANCELLED
BOOK   -> BOOKED -> activation as MARKET or LIMIT
                -> CANCELLED
```

Rejected submissions produce an HTTP error and rollback; they are not persisted as REJECTED blotter rows in this starter. Activating a BOOK changes its stored `order_type` to MARKET/LIMIT; prior booking remains visible through events. Modification/amendment is not implemented; cancel and submit another order.

### Matching and money

Only INR equities marked `paper_tradable=true` execute. Fills are all-or-none at the current ask for buys or bid for sells. There is no exchange connectivity, depth, queue priority, partial fill, slippage model, fee schedule, market-hours calendar, circuit filter, leverage, short selling, or order expiry policy. OPEN limits remain open until filled or cancelled.

A non-marketable limit buy reserves `quantity * limit_price`. A non-marketable limit sell reserves owned shares. BOOK drafts reserve nothing. A fill releases its reservation before checking/settling the actual amount, so price improvement returns unused cash. Cancelling releases reserved cash/shares.

Money uses SQL Numeric and Python Decimal, not binary float. Quote generation uses trigonometry only to generate a synthetic price; trading arithmetic rounds monetary values to paise and keeps average cost to six decimal places. Zero-quantity positions may remain as rows but are not shown as open holdings.

Every mutating account path locks in the order **Account -> Order -> Position**. The account lock serializes one customer's financial changes, preventing two simultaneous requests from both spending the same available cash or selling the same available shares. Database check constraints provide a second line of defense. PostgreSQL concurrency tests are included; SQLite test success does not prove row-lock behavior.

### Duplicate submissions

`POST /api/orders` requires an `Idempotency-Key`, unique per intended order. A uniqueness constraint covers `(user_id, idempotency_key)`. The normalized request hash distinguishes a true retry from reuse for another payload. Identical retries return the stored order with `replayed=true`; conflicting reuse returns 409. Equivalent decimal limits are normalized to two decimal places before hashing.

Cancellation is idempotent for an already-cancelled owned order. BOOK activation is not a new order creation: it acts on the same stored order and only succeeds while BOOKED. A repeated activation returns a conflict rather than creating another order.

### Settlement and valuation

Filled orders create illustrative next-weekday settlement entries using the Indian calendar date at trade time. Only weekends are skipped; exchange holidays and actual instrument settlement conventions are not modeled. Cash and holdings change immediately at fill. The worker later changes the marker from `PENDING_SIMULATED` to `SETTLED_SIMULATED`; it does not transfer real funds or securities.

Unrealized P&L and equity use available current marks. Missing/stale required marks produce an incomplete valuation rather than treating missing holdings as worthless. Delayed quotes may be displayed as delayed, but cannot execute paper orders. Portfolio returns, corporate actions and account-level performance histories are not implemented.

## Quotes and browser updates

Default synthetic quotes are deterministic for a symbol and three-second time bucket, so API and worker processes can independently derive consistent demo prices. They are not NSE/BSE or broker data. The same seed list also includes fictional reference-only derivatives/FX records.

The optional HTTPS gateway returns a normalized quote with source, timestamp, currency, delay flag, bid and ask. Source mismatch, HTTP errors, malformed data, stale execution prices and delayed execution prices fail closed. No failure silently substitutes a synthetic fill.

The authenticated WebSocket sends complete snapshots every three seconds. It validates the configured Origin and session initially and again for each snapshot. Session expiration/revocation terminates access. JavaScript attempts reconnects and polls periodically when disconnected. This is intentionally simple and not a high-volume tick distribution design. Snapshots show the most recent 200 orders and 100 settlement rows; paginated API access is available for orders.

The session chart stores at most 80 samples per symbol in browser memory. Refreshing the page clears its history. No historical bars are fabricated or downloaded by default.

## Transactional outbox and Kafka

Business changes and `OutboxEvent` inserts commit in the same PostgreSQL transaction. A background publisher selects unpublished events with row locking, sends to Kafka with acknowledgement, then marks them published. Transient failures retain the event with bounded backoff. Events use UUID identifiers, schema version 1, event type, aggregate ID, UTC occurrence time and a small payload without contact/profile details or credentials.

The Kafka consumer inserts activity rows with the event UUID as primary key. It commits the database before committing the Kafka offset. Duplicate deliveries are deduplicated. A crash after Kafka acceptance but before marking the outbox can cause redelivery: **this is at-least-once delivery, not exactly-once execution**. Paper fills happen in the HTTP/worker database transaction, not in this activity consumer.

Retries and multiple publishers can reorder events, even with aggregate-keyed Kafka messages. The current activity projection is append-only and does not depend on strict ordering. Production state projections need explicit aggregate versions, ordering rules, replay tooling and dead-letter handling. Unknown/malformed consumer messages currently stop/retry rather than being silently discarded; operator intervention can be necessary.

In database mode, the same event ID is projected locally. This is a deliberate deployment simplification, not a Kafka replacement suitable for proving distributed behavior.

## Durable email queue

Email jobs are inserted in the same business transaction as invitations, approvals and resets. Their message bodies are Fernet-encrypted because they contain secrets. A worker sends them and clears the encrypted body after provider acceptance. Recipient, subject, timestamps and status remain visible to administrators; raw message content/passwords are not returned by the admin API.

SMTP is not exactly-once. A worker crash after sending but before commit can cause a duplicate. A stable Message-ID is supplied, but recipients are not required to deduplicate it. The Resend adapter also uses the job UUID as an idempotency key, subject to the provider's retention window. A `SENT` status proves provider acceptance, not end-recipient delivery.

Failed sends retry up to six attempts, then become FAILED. The administrator can retry a retained failed job, or issue a new link when the old one expired. Cleanup purges retained mail bodies older than three days, expired sessions, and sufficiently old expired tokens. Cleanup runs every 120 worker ticks while the worker is alive. This is not a complete personal-data retention/deletion program.

## Scaling and reliability boundaries

The worker currently scans open limits in creation order and processes them one at a time; this is a small-demo design, not a high-throughput matching service. External calls happen while relevant job/account transactions hold locks. There is no lease-based work scheduler, HA Kafka cluster, partitioned ledger, guaranteed global ordering, read replica, tracing platform, SLO, or disaster-recovery automation.

Before scaling, separate feed ingestion from browser snapshots, add a single normalized quote fan-out, implement bounded/fair matching queues, isolate external delivery with leases, enforce consistent accounting snapshots, add a double-entry ledger and reconciliation, harden admin authentication, and test failure recovery on PostgreSQL with real infrastructure.
