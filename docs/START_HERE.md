# Start here: from a blank laptop to your first paper order

This guide assumes no existing Python, database, Kafka, or Redis installation. The recommended path uses Docker: it runs the application and all infrastructure in containers. You do **not** need to install PostgreSQL, Kafka, Redis, Java, Node.js, or npm separately.

Everything in this project is a demonstration. Use fictional profile information. Local emails go to Mailpit, not to Gmail or another real inbox. No deposits or real trades are possible.

## 1. Install the prerequisites

### Windows 10/11

1. Install Git for Windows from `https://git-scm.com/downloads/win`. Keep the usual installer defaults.
2. Install Python 3.12 from `https://www.python.org/downloads/`. Enable **Add Python to PATH** during installation. The Python launcher `py` is useful on Windows.
3. Install Docker Desktop using the official Windows instructions: `https://docs.docker.com/desktop/setup/install/windows-install/`.
4. Docker Desktop normally uses the WSL 2 backend. Follow Docker's current Windows/WSL requirements. When WSL is missing, open **PowerShell as Administrator**, run `wsl --install`, and restart when prompted. Hardware virtualization must be enabled when required by your machine.
5. Open Docker Desktop and complete its initial setup. Leave it running. Reopen PowerShell after installing these tools.

Verify in PowerShell:

```powershell
git --version
py -3.12 --version
docker --version
docker compose version
docker info
```

`docker info` must show a running server, not just the Docker client. If Python is installed under `python` rather than `py`, use `python` in the commands below. The main application still runs using Python 3.12 inside Docker.

### macOS

Install Git from `https://git-scm.com/downloads/mac` or Apple's command-line developer tools; install Python 3.12 from `https://www.python.org/downloads/`; install Docker Desktop for your Apple Silicon or Intel processor from `https://docs.docker.com/desktop/setup/install/mac-install/`. Start Docker Desktop.

```bash
git --version
python3 --version
docker --version
docker compose version
docker info
```

The standard-library-only configuration script also works with newer supported Python versions. Use Python 3.12 for the optional local development environment to match the container and CI target.

### Linux

Install Git, Python 3, and Python's virtual-environment support using your distribution's package manager. On Debian/Ubuntu these basics are commonly:

```bash
sudo apt update
sudo apt install git python3 python3-venv
```

Install Docker Engine and its Compose plugin using the **instructions for your actual distribution** at `https://docs.docker.com/engine/install/`. Docker Desktop for a supported Linux distribution is another option. Do not mix conflicting Docker installations.

```bash
git --version
python3 --version
docker --version
docker compose version
docker info
```

Follow Docker's documented permission setup. Membership in the Docker group grants powerful host access; do not grant it to untrusted users. Some installations require `sudo docker ...` until permissions are configured.

### Laptop resources and connectivity

The full stack runs seven containers, including a JVM-based Kafka broker. As a practical starting budget, an 8 GB laptop can be tight; 16 GB is more comfortable. Exact needs depend on Docker allocation and other applications. Allow several GB of free disk space for images and volumes. The first build needs internet access to download images and Python packages. Use the lighter stack in section 8 on a constrained machine.

## 2. Extract and open the project

Extract `growmoretrading.zip`. Open a terminal in the **inner `growmoretrading` directory containing `Dockerfile`, `compose.yaml`, `.env.example`, and `README.md`**. A ZIP extractor may create an extra outer folder.

Windows example (adjust the path to your actual extraction location):

```powershell
cd "$HOME\Downloads\growmoretrading"
Get-ChildItem -Force
```

macOS/Linux example:

```bash
cd ~/Downloads/growmoretrading
ls -la
```

Do not run commands while still viewing the ZIP as an archive. Keep hidden files when copying the project. Optional editor: open the folder in Visual Studio Code or another editor.

## 3. Generate your local configuration once

Windows:

```powershell
py -3.12 scripts/configure.py
```

macOS/Linux:

```bash
python3 scripts/configure.py
```

The script creates `.env` with a random app secret, encryption key, database password, and administrator password. It prints the administrator ID `ADMIN` and its generated password. Store that password privately. It is also in `.env` under `BOOTSTRAP_ADMIN_PASSWORD`.

**Do not commit `.env`, send it to someone else, put it in screenshots, or replace its encryption key after data has been created.** The script refuses to overwrite an existing `.env`. A database encrypted with one key cannot be read using a newly generated unrelated key.

You do not need an OpenAI key, a market-data key, a real email account, or a cloud account for local development.

## 4. Start the full stack

From the same project folder, with Docker running:

```bash
docker compose up --build -d
docker compose ps
```

The first command builds the Python image and starts PostgreSQL, Redis, Kafka, Mailpit, the API, a background worker, and a Kafka consumer. Startup runs Alembic migrations and creates the initial administrator and instrument records. Existing passwords and balances are not reset by normal restarts.

Observe startup when needed:

```bash
docker compose logs --tail=100 api worker consumer kafka
```

A service may briefly show `starting` while dependencies initialize. The API should become healthy; the worker and consumer should remain running. To have Compose wait for health checks explicitly:

```bash
docker compose up --build -d --wait --wait-timeout 300
```

This is a health-check timeout, not a promise about how quickly every laptop will build.

## 5. Open the website and email inbox

| Purpose | Local address |
| --- | --- |
| Public website | `http://localhost:8000` |
| Sign in | `http://localhost:8000/login` |
| Administrator interface | `http://localhost:8000/admin` |
| Client trading workspace | `http://localhost:8000/app` |
| Mailpit local inbox | `http://localhost:8025` |
| API readiness check | `http://localhost:8000/health/ready` |
| Development API documentation | `http://localhost:8000/docs` |

Use **localhost consistently**, not `127.0.0.1`, for the website unless you deliberately update `PUBLIC_BASE_URL`. Origin checks and emailed links must match the origin you actually use.

Opening `/app` without a trader session redirects to login. Opening `/admin` does not give an ordinary user administrator permissions. The APIs independently enforce authorization; hiding or showing a page is not the security boundary.

## 6. Walk through the complete customer journey

Use two browser profiles, or one normal window and one private/incognito window, so the administrator and customer do not overwrite each other's login cookie.

### A. Customer submits a request

In the customer window, open the public home page and use **Request an account**. For a local demo, use a fictional name, `learner@example.com`, a sample phone such as `+91 90000 00000`, a short message, and the consent checkbox. Submit the form.

The response is deliberately generic. The administrator sees the new request in the console. There is no automatic approval and no separate administrator-alert email in this version.

### B. Administrator sends the invitation

In the administrator window, visit `/login`. Sign in with `ADMIN` and the password printed by `scripts/configure.py`. Open the onboarding console, click **Review** on the request, then **Send invitation**.

The action queues an email. The background worker delivers it into Mailpit. Open `http://localhost:8025`, select the email titled **Growmoretrading: your demo onboarding link**, and copy its complete link into the customer window.

Local Mailpit captures all recipients. `learner@example.com` does not need to be a real inbox. This is intentionally different from public deployment.

### C. Customer completes the fictional profile

The invitation expires after 48 hours and can be submitted only once. The token appears after `#token=` in the email link. Copy the **whole** link, including that fragment.

Click **Use sample details**, review the fictional name/address/date of birth, and check consent. The only accepted identifier references are:

```text
PAN:     DEMO-PAN-0000
Aadhaar: DEMO-AADHAAR-0000
```

Do not replace these with real identifiers. Real document upload and real identity verification are not implemented. Submit the profile. The administrator now sees `SUBMITTED`; a receipt email is queued.

The browser removes the token from the address bar after reading it. Refreshing that page loses the in-memory token; reopen the email link when it is still valid, rather than bookmarking the stripped URL.

### D. Administrator approves the demo profile

In the administrator console, click **Refresh**, then **Review** on the submitted application. Inspect the fictional details and click **Approve demo profile**. Confirm the action.

The system creates a customer user ID and paper account, generates a temporary password, and queues the activation email. It includes the user ID, temporary password, and an activation link valid for 24 hours. The customer has not been logged in yet.

**Reject** sends an application-update email instead. Rejected applications are not reopenable through the current UI; use another test email for a new independent demo application.

### E. Customer changes the temporary password

Open the latest activation email in Mailpit and copy its full link into the customer window. The user ID is prefilled. Enter the temporary password from that email and a new password of 12-128 characters containing uppercase, lowercase, and a number. Confirm the new password and submit.

The temporary password cannot be used for ordinary login. After successful activation, the old link cannot be replayed. Reissuing activation invalidates earlier activation links **and** earlier temporary passwords.

### F. Customer logs in

Click **Continue to sign in**. Use the emailed customer ID, beginning with `GMT`, and the newly chosen password. The customer workspace opens with INR 1,000,000 of fictional starting cash.

The administrator account does not have a trading account. Use the customer ID, not `ADMIN`, for `/app`.

## 7. Place and inspect paper orders

**Market:** Select RELIANCE, Buy, MARKET, quantity 1, and submit. It fills using the current synthetic ask. Holdings and the same-page order blotter update. Buying at ask and valuing at last can immediately show a small negative unrealized P&L; that is the modeled spread, not an error.

**Limit:** Select RELIANCE, Buy, LIMIT, quantity 1, limit price `1.00`. With the default demo price range, this sits OPEN and reserves INR 1.00. Click **Cancel** in the blotter to release the reservation. A marketable limit fills at the quoted price when that price is at least as favorable as the limit. The worker checks open orders periodically while running; it does not reconstruct every intervening price tick.

**BOOK:** Select BOOK and save a draft. It has no financial effect until **Activate** is clicked in its blotter row. Leave its optional limit blank to activate as MARKET; set a limit to activate as LIMIT. Activation can fail if funds or holdings are insufficient at that later time.

**Sell:** Sell only shares actually owned and not already reserved by another order. There is no short selling, leverage, margin, or partial-fill model.

Inspect Holdings, Settlements, and Contract reference. The next-weekday settlement entries are illustrative and exclude weekends only, not exchange holidays. Balances update immediately in this simulation. Options, futures, CDS and currency records cannot be ordered.

The chart starts empty until multiple session samples arrive. It is not historical exchange data. The learning assistant works offline by default; enabling actual Gen AI is covered in [INTEGRATIONS](INTEGRATIONS.md).

## 8. Run a lighter local stack

Stop the full stack first without deleting data:

```bash
docker compose down
docker compose -f compose.lite.yaml up --build -d
docker compose -f compose.lite.yaml ps
```

The lite file is a **standalone Compose file**, not an override to combine with `compose.yaml`. It runs PostgreSQL, Redis, Mailpit, and the API. The API runs the worker in-process, and database events are projected without Kafka. The existing PostgreSQL volume is shared because both files use the same project and volume name. Always retain the same `.env` encryption key and database password.

Use `docker compose -f compose.lite.yaml ...` for every lite-stack command. To return to the full stack:

```bash
docker compose -f compose.lite.yaml down
docker compose up --build -d
```

## 9. Normal start, stop, and maintenance commands

```bash
# Stop without deleting containers or data.
docker compose stop
# Start existing containers again.
docker compose start
# Recreate/build after source or .env changes.
docker compose up --build -d
# Inspect recent output; Ctrl+C exits log viewing, not the containers.
docker compose logs -f --tail=100 api worker consumer
# Remove containers/network but retain named database volumes.
docker compose down
```

**Destructive fresh start:** `docker compose down -v` deletes the full stack's named volumes, including all demo accounts, orders, profiles and events. Use it only when you deliberately want to discard the data. It is not the usual troubleshooting command. Mailpit in this setup is an ephemeral inbox; its messages can disappear when its container is recreated, even when PostgreSQL persists.

There is no built-in backup scheduler. Before changing migrations or performing destructive operations, back up the database and protect the encryption key separately. Restoring only the database without its original key loses access to encrypted profiles and queued mail.

## 10. Optional: run Python directly for development

This route is for editing/debugging the API; Docker is still the simplest way to run the database, Redis, and Mailpit. Do not also start the Compose API on port 8000.

```bash
docker compose up -d postgres redis mailpit
```

Create a Python 3.12 virtual environment. Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

When PowerShell blocks activation, run the virtual environment's Python directly instead of changing machine-wide execution policy:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.cli bootstrap
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log
```

macOS/Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
alembic upgrade head
python -m app.cli bootstrap
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log
```

The generated `.env` uses host-side ports and `EVENT_BUS=database`, `RUN_INLINE_WORKER=true`, so this development path does not require Kafka. Full Compose explicitly overrides those settings inside its application containers. Do not use `--reload` on a public deployment.

## 11. Optional: skip onboarding for a developer-only account

For quickly testing the workspace, after the full stack is healthy:

```bash
docker compose exec api python -m app.cli create-demo-user --email developer-demo@example.com
```

It prints a new customer ID and random password. This **bypasses the onboarding flow** and should not replace your full workflow acceptance test. It is not a public registration endpoint and creates no real trading account.

## 12. Next steps

For source control and a public demo, follow [DEPLOYMENT](DEPLOYMENT.md). For failures, use [TROUBLESHOOTING](TROUBLESHOOTING.md). For test coverage and the limits of validation in the delivery environment, read [TESTING](TESTING.md) and [VALIDATION_REPORT](VALIDATION_REPORT.md).
