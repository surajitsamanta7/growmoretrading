# Validation report

Delivery date: **December 18, 2026**. This report distinguishes observed checks from checks merely supplied for you to run. It is not an audit, certification or guarantee of production readiness.

## Observed results

| Check | Result and scope |
| --- | --- |
| Automated Python suite | **94 passed, 2 skipped**; no failing tests in the final run |
| Statement coverage | **88.8%** of the configured application coverage set (1234/1390 statements); `app/cli.py` and `app/consumer.py` are explicitly excluded by configuration |
| Python runtime used here | Python 3.13.5; the Dockerfile and GitHub CI target Python 3.12, which was not independently run here |
| Database in local tests | Temporary SQLite, with test-only secrets and dummy accounts; not a substitute for PostgreSQL concurrency verification |
| Migration | Alembic initial schema upgrade, downgrade, then upgrade on an isolated SQLite database passed |
| Real local HTTP smoke | Uvicorn readiness, cookie/CSRF login, several paper order requests and account snapshots succeeded against a temporary SQLite database |
| WebSocket | Authenticated snapshot, login requirement and Origin checks passed via Starlette TestClient; not an actual browser network connection |
| Static frontend syntax | All browser JavaScript files passed `node --check` |
| Python/shell syntax | `compileall` and `sh -n scripts/start.sh` passed |
| Configuration generator | Generated fresh valid secret/key values in a temporary directory and refused to overwrite its `.env`; test secrets were not retained in the delivered folder |
| YAML | Compose, Render and GitHub workflow files parsed as YAML; this is not Docker Compose runtime/schema validation |
| Offline visual checks | Desktop 1440 px and mobile 390 px landing/workspace layouts rendered in Chromium, with no document-width overflow or observed page JavaScript errors in the preview harness |

The raw final test output is in [test-results.txt](test-results.txt).

## What the automated tests prove here

The API tests exercise request -> administrator invite -> fictional profile -> administrator approval -> temporary-password activation -> customer login. They also cover expiry/reissue/replay, role and ownership checks, password reset, sessions, CSRF, input limits, financial arithmetic, reservations, cancellation, BOOK activation, idempotency, quote freshness and provider-shape validation, queues, projection deduplication and migrations.

External HTTP adapters and the Kafka/Redis boundary behavior are tested with fakes. Those assertions verify what the code sends and how it handles responses/failures, **not** the compatibility or availability of a real provider account or infrastructure cluster.

## Checks not completed in this environment

**PostgreSQL row-lock concurrency:** two tests intentionally skipped because the available test database was SQLite. The GitHub PostgreSQL job and local commands in [TESTING](TESTING.md) are provided to run them properly.

**Docker/real infrastructure:** no Docker engine or live PostgreSQL, Redis, Kafka or SMTP service was available for a full-stack run. The required external client packages could not all be installed because package-network access was unavailable. Docker image builds, health checks, actual Kafka publication/consumption, actual Redis operations, and actual SMTP acceptance therefore remain unverified here. The supplied CI full-stack job and `scripts/stack_smoke.py` are checks to run, not pre-existing green results.

**Real email, model and quote providers:** no real Resend account, OpenAI model or licensed quote gateway was called. No real customer email was sent, no real identifier was verified, no subscription was purchased, and no real trade was placed.

**Live browser end-to-end:** a Playwright navigation attempt to the local server was blocked by the managed browser's URL policy. That policy was not changed. The included screenshots were instead rendered from supplied HTML/CSS and real local API fixture data, using an offline transport stub for the dashboard JavaScript. The dashboard preview explicitly says Offline UI preview. This verifies layout/rendering only; it does not prove cookie/CSRF/WebSocket behavior in an ordinary live browser. Follow the documented browser acceptance workflow on your laptop.

**Security/dependency audit and deployment:** no independent penetration test, load test, current vulnerability audit, full transitive dependency lock verification, cloud deployment, GitHub push or hosted CI execution was performed. The repository is prepared for those steps, not already published to your account.

## Recommended acceptance before sharing a public demo

Run the PostgreSQL and Docker CI jobs and inspect actual results; complete the live two-browser onboarding/order workflow; check current dependency advisories; configure a controlled administrator inbox and correctly scoped real email credentials; verify HTTPS, origin and secrets; and retain the paper-only/dummy-profile boundaries. For real financial activity, the much larger [production checklist](PRODUCTION_CHECKLIST.md) applies.
