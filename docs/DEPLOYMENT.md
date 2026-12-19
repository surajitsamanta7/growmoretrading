# GitHub and a low-cost public demo

This guide deploys a **paper-trading demonstration**, not a live financial service. Provider terms and quotas can change. Official references were checked on December 18, 2026; confirm eligibility, resource limits, and billing settings in your own accounts before creating resources. Sources are listed in [SOURCES](SOURCES.md).

## 1. Put the source on GitHub

Create a GitHub account and an **empty repository** named `growmoretrading`. Do not initialize another README, license, or .gitignore in the remote repository when importing this existing folder.

From the extracted project directory:

```bash
git init
git branch -M main
git status --short
```

Inspect `.gitignore`. It excludes `.env`, local databases, virtual environments, caches and runtime artifacts. Never force-add these files. The committed `.env.example` contains placeholders, not working credentials.

```bash
git add .
git diff --cached --stat
git status --short
git ls-files .env
```

The last command must produce **no output**. Inspect staged files before committing; `.gitignore` does not protect a secret you manually paste into source code.

```bash
git commit -m "Initial growmoretrading paper OMS"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/growmoretrading.git
git push -u origin main
```

Replace `YOUR_GITHUB_USERNAME`. Authenticate using GitHub's supported browser/credential-manager, SSH, or token flow; do not put a token in the remote URL or commit it. If Git asks for your author identity, configure your chosen name and email (a GitHub-provided no-reply email is suitable).

GitHub Actions includes a unit/API job, a PostgreSQL job with row-lock concurrency tests, and a Docker full-stack smoke job. **Their existence is not a claim that they have run successfully on your repository.** Review the actual workflow results after push. Actions quota and billing are account-dependent.

GitHub stores the code. **GitHub Pages cannot run this Python/FastAPI server**; it is static hosting. Do not enable Pages expecting the API, database, email worker, or WebSocket to execute there. [Official GitHub documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site).

## 2. Understand the hosted demo topology

The supplied `render.yaml` provisions one Docker web service. It does **not** provision paid workers or a Kafka cluster.

```text
GitHub source -> Render Docker web service
                   | FastAPI + one inline background worker
                   |-- external PostgreSQL (for example, Neon)
                   |-- HTTPS email API (Resend)
                   |-- optional external TLS Redis
                   `-- optional OpenAI / licensed quote gateway
```

In this mode, `EVENT_BUS=database` projects outbox events directly into the activity table. **Kafka is disabled**, not emulated. Leaving `REDIS_URL` empty uses bounded in-memory request throttling; this is acceptable only for a small, single-process demonstration and resets on restart. The full Kafka/Redis stack is available locally and on infrastructure that can run all its services continuously.

A wholly free, always-on brokerage-style platform is not what this configuration provides. Domains, market-data rights, model calls, higher quotas, persistent background processing, and higher reliability may cost money.

## 3. Create an external PostgreSQL database

One option is Neon's free plan, subject to its current quotas. Create a project/database near the Render service's region. In the database connection dialog, copy:

- The **pooled** connection string for `DATABASE_URL` (typically a hostname containing `-pooler`).
- The **direct** connection string for `MIGRATION_DATABASE_URL` (pooling disabled).

Both URLs must refer to the **same database, role and project**, not separate branches. Keep the provider's TLS parameters, including `sslmode=require` and any supplied channel-binding setting. Do not paste the wrapper `psql '...'` command; paste only the connection URL.

The application accepts `postgres://`, `postgresql://`, and `postgresql+psycopg://` prefixes and normalizes to psycopg. It disables connection-level prepared statements for pooler compatibility. Use the direct connection for migrations. [Neon's connection documentation](https://neon.com/docs/connect/connect-from-any-app).

Never use SQLite or a local uploaded `.db` file on Render: the web-service filesystem is ephemeral. This project's production configuration rejects SQLite. An external database is a separate service, not storage inside the app container.

## 4. Configure real email delivery

Create a Resend account and an API key. For delivery to arbitrary customer addresses, verify a domain you control and set `EMAIL_FROM` to a sender on that domain, for example:

```text
Growmoretrading Demo <onboarding@YOUR_VERIFIED_DOMAIN>
```

The domain in this example is a placeholder. Do not use the local `.example` sender for real mail. Resend's `onboarding@resend.dev` test sender is restricted to the email associated with the Resend account; it is suitable only for a one-recipient self-demo, not general onboarding. [Official restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain).

A domain may have its own cost. Provider quotas, approval policies, spam handling and actual delivery remain your responsibility. `SENT` in the console means the provider accepted the message, not that the recipient has read or necessarily received it.

The blueprint uses Resend's HTTPS API because Render free web services block the usual outbound SMTP ports 25, 465 and 587. Local Mailpit does not run on Render. [Render free limitations](https://render.com/docs/free).

## 5. Generate hosted secrets

On your own laptop, in the project directory:

```bash
python scripts/generate_keys.py
```

Use `py -3.12` or `python3` as appropriate. The script uses the standard library and prints a fresh `APP_SECRET`, Fernet `FIELD_ENCRYPTION_KEY`, and strong administrator password. Store them privately in a password manager. Do not commit them, post them in an issue, or use the local demo's password for a public service.

Keep `FIELD_ENCRYPTION_KEY` stable for the lifetime of the existing encrypted data. Automated key rotation is not implemented. The blueprint can generate `APP_SECRET` for you, but the encryption key still must be a valid Fernet key generated by this script.

## 6. Create the Render web service

Connect the GitHub repository in Render. Use **New -> Blueprint** with the repository's `render.yaml`, or create a **Docker Web Service** manually with equivalent settings. Select the Free plan explicitly when available and inspect the resource list before confirming. The supplied blueprint contains only one web service.

Use the repository root, `./Dockerfile`, and the default Docker command. Do not enter a separate Node build command. `scripts/start.sh` waits for the database, runs migrations, seeds the administrator/instruments, and starts one Uvicorn worker on the platform's `PORT`.

### Required configuration

| Variable | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `PUBLIC_BASE_URL` | The exact assigned HTTPS origin, such as `https://YOUR-SERVICE.onrender.com`; no path |
| `APP_SECRET` | Fresh random secret, at least 32 characters, or the blueprint-generated value |
| `FIELD_ENCRYPTION_KEY` | Valid key from `scripts/generate_keys.py` |
| `DATABASE_URL` | External pooled PostgreSQL URL with TLS parameters |
| `MIGRATION_DATABASE_URL` | Direct URL to the same PostgreSQL database |
| `SECURE_COOKIES` | `true` |
| `BOOTSTRAP_ADMIN_EMAIL` | Your real controlled administrator email |
| `BOOTSTRAP_ADMIN_PASSWORD` | Fresh strong generated password |
| `EMAIL_BACKEND` | `resend` |
| `RESEND_API_KEY` | Secret API key for the correct account/domain |
| `EMAIL_FROM` | Verified sender, or restricted test sender for your own address only |
| `EVENT_BUS` | `database` |
| `RUN_INLINE_WORKER` | `true` |
| `WORKER_INTERVAL_SECONDS` | `15` for the hosted demo |
| `REDIS_URL` | Empty for single-process demo, or a supported `rediss://` TCP URL |
| `MARKET_DATA_PROVIDER` | `demo` |
| `AI_PROVIDER` | `offline` |
| `FORWARDED_ALLOW_IPS` | `*` only behind Render's trusted ingress as supplied in the blueprint |

The service name may receive a suffix if the requested name is unavailable. After Render assigns its real URL, ensure `PUBLIC_BASE_URL` matches it **exactly**, then redeploy/recreate the service configuration before testing links. A wrong origin causes CSRF/WebSocket failures and bad email links.

Do not copy `FORWARDED_ALLOW_IPS=*` onto a raw internet-exposed VPS. Only trust actual ingress proxies; otherwise spoofed forwarding headers can undermine IP-based throttling. Keep one Uvicorn worker while using the inline worker and in-memory fallback.

## 7. Validate the deployment

Open `/health/ready`, then the public website and `/login`. Production deliberately disables `/docs` and `/openapi.json`; a 404 there is expected.

Log in as ADMIN. Submit a request using an email that your provider is permitted to reach. Complete the invitation, fictional-profile review, approval, activation and first paper order. Check provider logs for email acceptance and the application console for FAILED mail jobs.

Exercise a non-marketable limit, cancellation, a BOOK activation, logout and password reset. Check the actual GitHub CI output. Do not use real identity details merely because the service now has a public HTTPS address.

## 8. Important free-tier limitations

Render currently spins down a free web service after 15 minutes without qualifying inbound traffic. Its local filesystem is not persistent, and free worker processes are not provided by this blueprint. When the process sleeps or restarts, **inline matching, mail delivery, retries and cleanup stop**. Durable jobs remain in PostgreSQL and resume when the process is running, but there is no guarantee of prompt delivery or continuous limit-order evaluation. Historical price movements are not replayed when it wakes. [Official limits](https://render.com/docs/free).

Even when nobody is using the UI, the inline worker performs database queries while its process is awake. That can consume the external database's free compute/traffic allowance and delay scale-to-zero. Live dashboard snapshots also generate database traffic. Monitor actual usage rather than assuming an idle-looking web page costs nothing.

Free quotas, build minutes, bandwidth, email allowances and account eligibility can cause suspension or charges, depending on provider settings. Review spend limits. Do not run artificial keep-alive traffic to evade a provider's free-tier restrictions.

An always-on worker, managed Kafka, production email reputation, licensed real-time quotes, secure identity verification and regulated operations require a separate deployment and operating budget. [PRODUCTION_CHECKLIST](PRODUCTION_CHECKLIST.md) describes the gap.

## 9. Optional external Redis

A service such as Upstash can provide Redis with TLS, subject to current plan limits. This code uses **redis-py over TCP**, so provide a connection string of the form:

```text
rediss://default:PASSWORD@HOST:PORT/0
```

Use the provider's actual Redis/TCP credentials, not an HTTP REST endpoint or REST token. Never disable certificate verification. Set `REDIS_URL` as a secret and redeploy. When Redis is configured but unavailable in production, rate-limited operations fail closed rather than silently dropping distributed limits. See [INTEGRATIONS](INTEGRATIONS.md).

## 10. Updating and rolling back

Commit source changes and push to the deployment branch. Confirm the resulting CI and deployment status. Back up PostgreSQL before schema changes; Render source rollback does not automatically undo database migrations. The included startup migration approach is for a single-instance demo. Production should use an explicitly controlled migration job and compatibility-tested rollouts.

Changing `BOOTSTRAP_ADMIN_PASSWORD` alone does not reset an existing administrator: bootstrap intentionally leaves existing accounts unchanged. Use the email password-reset flow or the documented local CLI recovery with carefully controlled database credentials. Never print hosted secrets in logs while troubleshooting.
