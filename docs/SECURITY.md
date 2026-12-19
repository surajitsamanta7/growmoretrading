# Security scope and operating notes

This starter includes useful security controls, but has not received an independent security audit and is not certified for financial services. Keep public deployments in clearly labeled demonstration mode. Never collect real identity documents or accept real funds with this implementation.

## Controls implemented

Passwords use Argon2. Temporary passwords are blocked from ordinary login, and activation requires replacement. Session and one-time tokens are random; their stored forms are SHA-256 digests. One-use links expire and can be revoked/reissued. Logout, password reset and activation revoke appropriate sessions.

Cookie sessions are HttpOnly, SameSite and Secure in production. State-changing requests require a signed CSRF cookie/header pair and JSON. Supplied browser Origins must match the configured origin. WebSockets independently validate Origin and periodically recheck the session. Role and ownership enforcement happen in the API, not merely in the frontend.

The demo-profile payload and queued email bodies are Fernet-encrypted. Email message bodies are erased from the application database after provider acceptance. The admin email interface exposes status/metadata, not tokens or passwords. Real Aadhaar/PAN formats and all identity-file uploads are rejected by design. Input length, type, request-size and password constraints are enforced server side.

Login/request throttling uses Redis when configured; a bounded in-memory fallback is available only for a small demo. Production with a configured but failed Redis does not silently disable throttling. CSP, no-referrer, frame restrictions, MIME sniffing protection and production HSTS are set. Dynamic UI strings are escaped or assigned via textContent. The default application has no external analytics scripts or frontend AI keys.

Financial mutations use Decimal, row locks, ownership checks, idempotency keys and database constraints. Event payloads avoid contact/profile fields and credentials. Docker runs the application as a non-root user, and local infrastructure ports bind to loopback. Secrets are generated locally and excluded from Git/Docker build context.

## Important limitations

**Not all personal data is field-encrypted.** Names, email addresses, phone numbers, request messages, review notes and delivery metadata are normal database fields. The encryption helper covers the fictional profile payload and queued mail bodies. Use database/storage encryption, strict network access, least-privilege credentials, encrypted backups and appropriate privacy controls. Do not claim the entire system stores no personal information.

The temporary password and activation link are sent in the same email, following the requested demo flow. They are not independent factors. Anyone who compromises that email may obtain both. A real service should use a reviewed enrollment design, stronger admin and customer authentication, MFA/passkeys, secure recovery and identity verification. Admin MFA, step-up authentication, device management and suspicious-login detection are **not implemented**.

The app has no approved KYC provider, official Aadhaar/PAN validation, bank verification, legal identity proof, sanctions workflow or financial licensing. The dummy-reference form is not made compliant by encryption or an administrator clicking Approve.

Stored contact/message fields could contain information users enter despite warnings. No automated PII detector, full retention schedule, self-service data export/deletion, consent-versioning system, legal-hold workflow or privacy-policy generator is included. Do not collect real identity numbers in free-text fields.

The activity table is an operational projection, not an immutable regulatory audit journal. Administrators cannot change trade balances through the provided UI, but database operators can still modify records. There is no tamper-evident audit chain, segregation-of-duties approval workflow, formal ledger or independent reconciliation.

Rate limiting is not a WAF or DDoS defense. Multiple parallel password hashes and many live WebSockets can exhaust a small free instance. Add upstream controls, active connection limits and capacity tests before opening a high-traffic service. A process-local fallback does not coordinate across replicas. The configured proxy trust boundary must be correct.

## Secret handling

Keep `.env`, database URLs, Fernet keys, admin passwords, API keys and session cookies out of source control, issue trackers, screenshots and browser bundles. The committed test passwords are disposable fixture values for isolated test databases, not production credentials. `scripts/configure.py` and `scripts/generate_keys.py` generate real random values for your own environment.

A Fernet key is required to read existing encrypted profiles and queued messages. Losing it is not fixed by generating a new key. Key rotation and re-encryption tooling are not included. Back up the key separately from the database with access controls and a recovery procedure.

If a secret is committed, immediately revoke/rotate it at the source and follow GitHub's documented sensitive-data removal process. Deleting it in the latest commit does not erase old commits or copies. Rotating the app signing secret affects CSRF validation; it does not itself delete all existing database sessions. Revoke sessions explicitly after an incident.

Production startup rejects weak/missing signing/encryption configuration, non-HTTPS public origins, insecure cookies and SQLite. These checks do not validate every operational setting or replace a security review.

## Logging and email

Default Uvicorn access logs are disabled in startup. Bearer tokens are URL fragments, not server query parameters. Validation errors omit input values. Provider-error records retain exception type rather than full secret-bearing responses. These choices reduce accidental exposure, but upstream proxies, exception logging, database tools and email providers still require their own secure configuration and review.

Mailpit is a local testing inbox with no authentication in this Compose setup. Never expose its ports publicly or tunnel it for real onboarding. It contains activation secrets. Real SMTP/Resend providers and recipient mailboxes receive the plaintext email content by necessity; the database's encrypted queue does not make email an end-to-end encrypted channel.

## Before any public demo

Use a real controlled admin email, generated secrets, HTTPS, secure cookies and PostgreSQL. Keep `MARKET_DATA_PROVIDER=demo`, `AI_PROVIDER=offline` unless deliberately configuring the optional services. Verify the exact public origin, provider delivery permissions, secret exclusion and CI results. Add an accurate privacy/contact statement for whatever non-sensitive contact data your demo accepts. Limit access and usage; review failed jobs and logs without exposing them publicly.

For a real business launch, complete [PRODUCTION_CHECKLIST](PRODUCTION_CHECKLIST.md) with qualified security, privacy, compliance and brokerage/provider support. This document describes software behavior, not legal advice or a statement of compliance.
