# Testing and acceptance checks

Read [VALIDATION_REPORT](VALIDATION_REPORT.md) for observed results and unavailable checks. The repository's test and CI configuration does not imply Docker, PostgreSQL, Kafka or an external provider were exercised in the delivery environment.

## Automated API/service tests

Create/activate a Python 3.12 virtual environment as in [START_HERE](START_HERE.md), then:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m pytest --cov=app --cov-report=term-missing
```

You do **not** need to generate a local `.env` or start Docker to run default tests. `tests/conftest.py` supplies random test secrets, a temporary SQLite database, memory email delivery, no Redis, the database event mode, and offline AI. It never intentionally uses the application's `DATABASE_URL`.

The tests cover the full onboarding API sequence, activation/reissue/expiry/replay, encrypted fictional profile, rejection of real identifier formats, password reset, session revocation, roles, CSRF, request sizes, browser page/template availability, authenticated WebSocket behavior via TestClient, order arithmetic/reservations/idempotency, BOOK transitions, feed freshness, ownership, CSV, settlement markers, email retries, outbox behavior, mocked provider requests, and migration upgrade/downgrade.

SQLite does not honor PostgreSQL `SELECT FOR UPDATE`. The two PostgreSQL concurrency tests skip by design on SQLite. Tests and preview data never represent real market execution or real identity verification.

## Run PostgreSQL concurrency tests locally

Use an isolated, disposable PostgreSQL test database. **The suite drops and recreates application tables before every test. Never point it at an account/order database you need to preserve.** The URL's database name must end in `_test` as an additional guard.

One option is a disposable container on a different host port:

```bash
docker run --rm --name gmt-pg-test -e POSTGRES_USER=gmt -e POSTGRES_PASSWORD=ephemeral_test_only -e POSTGRES_DB=gmt_test -p 127.0.0.1:55432:5432 -d postgres:16-alpine
docker exec gmt-pg-test pg_isready -U gmt -d gmt_test
```

After readiness, macOS/Linux:

```bash
export TEST_DATABASE_URL='postgresql+psycopg://gmt:ephemeral_test_only@localhost:55432/gmt_test'
python -m pytest -q
unset TEST_DATABASE_URL
docker stop gmt-pg-test
```

PowerShell:

```powershell
$env:TEST_DATABASE_URL='postgresql+psycopg://gmt:ephemeral_test_only@localhost:55432/gmt_test'
python -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
docker stop gmt-pg-test
```

The password above is a disposable local test value, not a deployment password. Install `psycopg[binary]` through the project's requirements before running this. The PostgreSQL CI job performs the same class of test on a dedicated `gmt_test` database.

## Actual full-stack smoke test

After the full Compose stack is healthy:

```bash
docker compose exec -T api python -m scripts.stack_smoke
```

This development-only smoke test verifies API/database readiness, Redis set/get, a committed event passing through the actual configured publisher/consumer into Activity, and a queued test email accepted by the configured local SMTP service. Run it only in the local development setup. It is not an independent security audit, load test or broker integration test.

GitHub Actions also attempts `docker compose config --quiet`, full stack startup, this smoke check, and cleanup. Inspect its logs on your repository; a passing result there is the evidence for those services, not the test file's existence.

## Browser acceptance checklist

Follow section 6 of [START_HERE](START_HERE.md) using separate customer/admin browser contexts. Verify form validation, pending statuses, emails in Mailpit, invitation/activation links, required password replacement, and trader-only workspace access. A second use of a consumed link must fail. Reissue must invalidate old tokens/passwords. Normal login with the temporary password must fail.

Buy a market order and inspect cash/holdings/blotter. Place/cancel a non-marketable limit and observe reservations. Create/activate a BOOK draft. Attempt overspending, selling unowned shares and ordering a reference-only contract through the API. Check CSV download, offline learning explanations, quote updates and session expiry/logout. Reduce the browser to a narrow mobile viewport and verify horizontal tables scroll within their cards rather than expanding the whole page.

Use browser developer tools to inspect failed network requests and JavaScript errors. Do not paste activation tokens, passwords or cookies into public bug reports. This delivery includes static desktop/mobile rendering previews, but managed browser policy prevented live localhost navigation for end-to-end UI automation in the creation environment.

## Dependency and code checks

```bash
python -m compileall -q app scripts tests
python -m pip check
python -m pip_audit -r requirements.txt
```

`pip-audit` needs access to current advisory data; it was not run successfully in the offline delivery environment. Treat a dependency pin as reproducibility support, not a promise that it is the newest or free of vulnerabilities. Top-level packages are pinned; the repository is not a hash-locked transitive dependency supply chain. Review advisories and test upgrades before exposing the service.

When Node is already installed, browser script syntax can also be checked with `node --check app/static/FILENAME.js`. Node is **not** required to run the application. The CI workflow checks all the browser scripts.
