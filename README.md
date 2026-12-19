# growmoretrading

**A Python/FastAPI order management system with a complete demo onboarding journey and a paper-trading workspace.**

> Educational demonstration, not a licensed brokerage, real KYC service, exchange connection, or investment product. Default quotes are synthetic. Never enter real Aadhaar, PAN, bank details, or identity documents.

Start here: **[Blank-laptop setup and first complete walkthrough](docs/START_HERE.md)**.

![Growmoretrading workspace](docs/screenshots/dashboard.png)

*UI preview rendered from a temporary paper account. The preview uses an offline browser transport; it is not evidence of a live exchange feed or completed browser end-to-end testing. See [validation](docs/VALIDATION_REPORT.md).*

## What is included

| Area | Implemented behavior |
| --- | --- |
| Public website | Responsive company/demo overview and access-request form |
| Administrator | Request review, expiring invitation, fictional profile review, approve/reject, activation reissue, mail status/retry, activity stream |
| Onboarding | One-use emailed profile link; encrypted fictional profile; emailed user ID, temporary password, and activation link; mandatory password replacement |
| Authentication | Argon2 password hashing, revocable server-side sessions, role checks, CSRF protection, password reset, throttling |
| Trading | INR equity paper MARKET and LIMIT orders; BOOK parked drafts; cancellation; cash/share reservations; duplicate-request protection |
| Workspace | Updating synthetic quotes, session chart, holdings, cash and P&L, same-page order blotter, CSV export |
| Contract reference | Fictional options, futures, currency derivatives (CDS), FX references, maturity/strike/currency; **not executable** |
| Settlement | Illustrative next-weekday dates and pending/settled markers; not real clearing |
| Events | PostgreSQL transactional outbox, Kafka publisher, idempotent activity consumer |
| Redis | Distributed request throttling and quote caching; never the cash ledger |
| Email | Local Mailpit inbox, SMTP/STARTTLS adapter, or Resend HTTPS adapter |
| Gen AI | Optional OpenAI Responses API educational explanations; offline deterministic guide by default |
| Delivery | Dockerfiles, full/lite Compose, Alembic migration, tests, GitHub Actions, Render demo blueprint |

### Explicit scope decisions

**BOOK means a parked order draft**, not a depth-of-market order book, bracket order, or exchange-specific order type. Activating it turns it into a MARKET order, or a LIMIT order when it has a limit price. No cash or shares are reserved while it remains BOOKED.

**CDS means currency derivatives segment** here, not credit-default swaps. The derivatives and FX instruments are fictional, reference-only records. The only executable instruments are the five seeded INR equities, using simulated execution.

The profile form accepts only `DEMO-PAN-0000` and `DEMO-AADHAAR-0000`. Real identifier formats and all file uploads are deliberately unsupported. An administrator's approval is a **demo review**, not identity verification.

The company information is clearly labeled as demo branding. Replace it with your verified business information before presenting the site under an actual business identity; do not invent registrations or licenses.

## Quick start

Install Docker Desktop/Compose and Python first. From the extracted folder containing this README:

```bash
python scripts/configure.py
# On macOS/Linux use python3; on Windows with Python 3.12 use py -3.12.
docker compose up --build -d
docker compose ps
```

Open `http://localhost:8000` and the local email inbox at `http://localhost:8025`. Use `http://localhost:8000/login` for administrator login. The administrator ID is `ADMIN`; the setup script generates a unique password and stores it in your local `.env`. There is no shared default password.

Follow the full request -> invite -> profile -> approval -> activation -> login journey in [START_HERE](docs/START_HERE.md). Administrator and trader roles use different accounts.

For a smaller local stack without Kafka:

```bash
docker compose -f compose.lite.yaml up --build -d
```

Do not run the two Compose files simultaneously. Stop the currently running stack before changing modes.

## Architecture

```text
Browser: public site / admin console / client trading workspace
                  | HTTPS + cookies + CSRF / authenticated WebSocket
                  v
             FastAPI application
              |       |       |
       PostgreSQL   Redis   Quote adapter / optional educational AI
              |
   transactional outbox + encrypted mail jobs
              |
        Background worker -----> SMTP / Resend
              |
            Kafka -----> activity consumer -----> PostgreSQL projection
```

This is a **modular monolith with separate worker and consumer processes**, not a fleet of independently deployable trading microservices. It keeps local setup understandable while using real transaction and event boundaries. In the hosted/lite demo, one in-process worker projects the database outbox directly without Kafka.

## Repository map

```text
app/
  api/                 Authentication, onboarding, admin, trading endpoints
  services/            Trading, market data, onboarding, mail, events, AI
  templates/           Jinja HTML pages
  static/              Responsive CSS, browser JavaScript, favicon
  config.py            Validated environment settings
  models.py            SQLAlchemy models and constraints
  security.py          Passwords, encryption, tokens, roles, CSRF
  worker.py            Matching, settlement markers, mail, outbox, cleanup
  consumer.py          Kafka activity projection
  cli.py               Bootstrap and development/recovery commands
migrations/            Versioned Alembic schema
scripts/               Setup, startup, key generation, full-stack smoke check
tests/                 API, service, security and PostgreSQL concurrency tests
docs/                  Setup, deployment, architecture, security, API, validation
.github/workflows/     SQLite, PostgreSQL and Docker-stack CI jobs
compose.yaml           PostgreSQL + Redis + Kafka + Mailpit + API/worker/consumer
compose.lite.yaml      PostgreSQL + Redis + Mailpit + API with inline worker
render.yaml            Single-service, free-tier-oriented public DEMO configuration
```

## Guides

- [START_HERE](docs/START_HERE.md): installation from a blank Windows, macOS, or Linux laptop, first login, complete workflow, common commands.
- [DEPLOYMENT](docs/DEPLOYMENT.md): GitHub upload, Render + external PostgreSQL, secrets, realistic free-tier limitations.
- [ARCHITECTURE](docs/ARCHITECTURE.md): states, transactions, event delivery, account locking, simplifications.
- [API](docs/API.md): routes, authentication, CSRF-aware Python client, idempotency.
- [INTEGRATIONS](docs/INTEGRATIONS.md): email, optional quote gateway, Redis, Kafka and optional Gen AI.
- [SECURITY](docs/SECURITY.md): implemented controls and important missing production controls.
- [TESTING](docs/TESTING.md) and [VALIDATION_REPORT](docs/VALIDATION_REPORT.md): reproducible tests and exactly what was verified.
- [TROUBLESHOOTING](docs/TROUBLESHOOTING.md): database, Docker, links, email, login, orders and deployment issues.
- [PRODUCTION_CHECKLIST](docs/PRODUCTION_CHECKLIST.md): work required before any real financial service.
- [SOURCES](docs/SOURCES.md): official external documentation checked for this delivery.

## Not included

No real-money accounts, deposits, withdrawals, broker credentials, exchange routing, actual Aadhaar/PAN verification, document uploads, corporate actions, fees/taxes, margins, short selling, partial fills, options/futures execution, official settlement calendar, or market-data subscription. There is no customer support, compliance approval, reliability guarantee, or production security certification.

## License

MIT; see [LICENSE](LICENSE). Third-party services, data rights, and dependencies have their own terms.
