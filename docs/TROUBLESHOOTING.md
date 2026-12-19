# Troubleshooting

## Docker cannot connect / command not found

Start Docker Desktop, reopen the terminal, and run `docker info` and `docker compose version`. Windows may require the WSL/virtualization setup and a restart described in the official Docker instructions. Linux may require documented daemon/permission setup. The old `docker-compose` executable is not the command used in this guide.

## The first build cannot download packages or images

Check your internet connection, proxy/firewall and Docker registry access. The Dockerfile uses normal PyPI packages and public images, so the first build is not offline. Do not remove security software or disable TLS to work around downloads. Retry after the network issue is resolved. Dependencies are pinned; consult provider/package release documentation before changing a pin.

## `.env` already exists

This is a protection, not a failure. Use the existing configuration. Do not delete/regenerate its encryption key when keeping an existing database. To intentionally start completely fresh, preserve any needed backups first, delete the appropriate development volumes, and only then replace configuration. Never run a destructive reset against your hosted database.

## PostgreSQL authentication fails after changing a password

A PostgreSQL Docker volume retains its initialized database users and passwords. Editing `POSTGRES_PASSWORD` in `.env` does not change the password inside an existing database. Restore the old correct configuration or deliberately change the database user's password using an authenticated administrative connection. Deleting the volume is a data-destroying fresh start, not a password-reset mechanism to use casually.

## Port is already in use

Stop the conflicting development service, or deliberately change the host port. For the web app, edit both `APP_PORT=8080` and `PUBLIC_BASE_URL=http://localhost:8080`, then recreate the API/worker/consumer so emailed links and Origin checks agree. Container port 8000 remains unchanged. Change PostgreSQL/Redis/Mailpit host mappings separately only when needed; their internal Compose service ports do not need to change.

## CSRF error / WebSocket connection rejected

Use exactly the configured origin, including scheme, host and port. `localhost` and `127.0.0.1` are not interchangeable origins. Reload the page to initialize CSRF. Do not reuse a pre-login CSRF value after login rotated the cookie. Ensure cookies are allowed. HTTPS/secure cookies are required on public deployments; secure cookies are not sent to an ordinary HTTP local server.

Reverse proxies must preserve the intended public scheme/host configuration. The application generates links from `PUBLIC_BASE_URL`, not an arbitrary request Host header. After an environment edit, recreate/redeploy processes; a plain `docker compose restart` does not load changed container environment values.

## Administrator cannot log in

Use `ADMIN` and the generated password in your local `.env`, not a made-up default. Bootstrap does not replace an existing administrator password after you change the variable. For deliberate local recovery, edit `BOOTSTRAP_ADMIN_PASSWORD` to a new strong value, recreate `api`, then run:

```bash
docker compose up -d --force-recreate api
docker compose exec api python -m app.cli reset-admin
```

This revokes administrator sessions and resets the existing account found by `BOOTSTRAP_ADMIN_EMAIL`. Do not change that email while trying to locate the old account. Hosted demos should normally use the registered email password-reset flow. Free hosting may not provide interactive shell access; do not assume a shell is available.

## No customer ID/password is available

Customer credentials are created only after invitation, fictional-profile submission and administrator approval. Open the latest activation email. `ADMIN` is not a customer. The optional `create-demo-user` CLI creates a developer account directly but deliberately bypasses onboarding.

## Invitation or activation link is invalid

Copy the entire latest email link, including `#token=...`. Tokens expire, are single-use, and are invalidated by reissue. The browser removes a token from its address bar after reading it, so a later refresh of that stripped URL has no token. Reopen the valid original link or ask the administrator to reissue it. Use the temporary password from the **same latest activation email**, not an older email.

## Local email is not in Gmail

That is expected. Local development routes all mail to Mailpit at `http://localhost:8025`. Check the worker and admin email status. The full worker/consumer wait for dependencies, including Kafka, at startup. Lite mode uses the API's inline worker instead.

```bash
docker compose ps
docker compose logs --tail=100 worker api kafka
```

Mailpit's message inbox is ephemeral in this Compose setup. Recreating its container may remove old emails while the PostgreSQL queue still records them as SENT and has already purged their bodies. Reissue the invitation/activation or request a new reset link rather than expecting the app to recover a purged email.

## Hosted email is FAILED or not received

Check the actual provider dashboard, sender-domain verification, API-key permissions and recipient restrictions. Resend's testing domain cannot send to arbitrary recipients. Free Render blocks common outbound SMTP ports; use the configured HTTPS backend. A SENT job reflects provider acceptance, not delivery to the recipient. Check spam folders and provider bounce information. The app does not yet consume bounce/delivery webhooks.

Retry FAILED retained mail after correcting the cause. If the link expired, create a new invitation/activation/reset instead. Cleanup eventually erases unsent encrypted mail bodies, so old jobs may not be retryable.

## Profile rejects real PAN/Aadhaar

This is intentional. Only the two exact dummy references are accepted, and no upload endpoint exists. Do not bypass these checks to collect real documents on a demonstration/free deployment. Real onboarding requires a separately designed and authorized verification integration.

## Quotes change, but are these real market prices?

No: `MARKET_DATA_PROVIDER=demo` is synthetic. The source label is shown in the workspace. Optional HTTP mode requires your own authorized normalized feed. If the feed is unavailable/stale/delayed, executions are blocked rather than using an invented fallback price. A fresh external feed still does not make orders real.

## A limit stays OPEN

The price may not meet the limit, the quote may be unavailable/stale/delayed, or the worker may be stopped. An OPEN buy reserves cash and an OPEN sell reserves shares. The worker samples prices while running; it does not guarantee a fill for a price touched between samples, during downtime, or while a free host sleeps. Cancel the order to release its reservation.

## BOOK does nothing / cannot activate

BOOK is intentionally a draft with no reservation. Click Activate. Funds and holdings are checked at activation time; a draft can be unaffordable later. With a limit it becomes LIMIT; without one it becomes MARKET. It is not a bracket order or an exchange order book.

## Options/CDS/currency orders are rejected

They are reference-only in this starter. Executable options/futures/FX need their own contract, lot, expiry, margin, exercise, settlement and broker integration work. CDS is interpreted as currency derivatives, not credit-default swaps.

## Kafka activity is missing but orders exist

Paper orders commit to PostgreSQL independently of activity publication. Check pending outbox counts, Kafka health and worker/consumer logs. Publication retries are durable. Duplicate messages are expected and the activity projection deduplicates by event UUID. Database mode intentionally does not use Kafka. There is no operator dead-letter/replay UI yet.

## The hosted service wakes slowly / queued jobs wait

Free hosting can suspend the web process while idle. The inline worker cannot run during suspension. Visit the service and inspect it when running; do not depend on it for time-critical email or order matching. PostgreSQL keeps durable jobs, but the service does not replay historical price opportunities. Do not evade provider limits using artificial keep-alive traffic.

## API docs are 404 on the hosted demo

Production disables `/docs` and `/openapi.json`. Use the local docs and [API guide](API.md). The development Swagger UI fetches CDN assets, so it may not render on a machine with no internet even though normal application pages work.

## Need more diagnostic information

Inspect `docker compose ps`, scoped recent service logs, the admin's mail/event status, and your cloud provider dashboards. Share sanitized error types and timestamps, not full `.env` files, URLs with credentials, cookies, activation fragments, or real user details.
