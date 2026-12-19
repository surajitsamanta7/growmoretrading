# Before any real financial service

This repository is a demonstrator, not a shortcut to running a brokerage. The following are engineering and operating workstreams, not a legal compliance determination or an exhaustive launch checklist. Engage the appropriate jurisdiction-specific professionals and authorized providers.

## Identity, privacy and access

Replace dummy KYC with an authorized provider workflow and validated callbacks. Minimize identity collection; avoid storing raw identity documents unless there is a reviewed basis and secure storage design. Implement consent/version tracking, retention/deletion, access logging, provider contracts, incident handling and data-subject processes. Add strong administrator MFA/passkeys, step-up approval, least-privilege roles, segregation of duties, secure recovery and customer session/device management.

Do not simply remove the dummy-identifier validation or enable uploads. An identifier-shaped string and a manual Approve button are not verified identity.

## Trading and accounting

Integrate an authorized broker/execution provider with verified sandbox tests. Define order states, exchange acknowledgments, trade executions, reject handling, cancel/replace races, partial fills, recovery and reconciliation. Add pre-trade risk, trading hours, instrument eligibility, quantity/tick/price bands and per-market rules. Use a proper double-entry cash/securities ledger, immutable trade records, corporate actions, fees/taxes and reconciled statements.

Options/futures/currency execution needs contract masters, lot sizes, expiry/exercise, margin and risk, instrument-specific settlement and currency handling. Credit-default swaps would be an entirely different product domain from the CDS interpretation used here. Do not represent fictional reference records as real contracts.

## Market data and settlement

Obtain feed access and redistribution rights appropriate to your use. Build normalized ingestion, sequence/gap handling, timestamps, freshness checks, a quote fan-out, entitlement enforcement and trustworthy historical data. Use official calendars and settlement conventions through appropriate sources/providers. Reconcile actual cash/securities movement; do not reuse the next-weekday demo marker as a real settlement engine.

## Infrastructure and operability

Use continuously available infrastructure, controlled migrations, backups with tested restores, replicated durable storage, restricted networking/TLS, managed secrets and key rotation. Define monitoring, audit trails, traces, alerting, SLOs and incident runbooks. Kafka needs appropriate replication, ACLs, schema evolution, consumer lag monitoring, dead letters and replay policies. Delivery queues need leases, duplicate handling, backpressure and isolation from trading transactions.

Run load, soak, failure-injection, concurrency, backup/recovery and disaster-recovery tests with PostgreSQL and the real adapters. Free sleeping web instances are unsuitable for continuous matching or time-critical operations. HTTP readiness alone does not prove workers, broker, provider delivery or financial reconciliation are healthy.

## Security and software supply chain

Perform threat modeling, independent review and penetration testing. Strengthen active connection limits, WAF/edge controls, dependency/advisory scanning, artifact provenance and least-privilege database roles. Pin and verify images/dependencies with a repeatable update policy. Eliminate secrets from logs and support workflows. Test migrations and rollbacks against production-like data without using real personal data in development.

## AI governance

Keep AI outside execution and identity approval. Establish evaluation, grounding, privacy controls, output labeling, abuse controls, budgets and human review for any expanded feature. A model explanation is not an official rulebook or investment recommendation. Do not transmit identity or portfolio information by merely adding it to a prompt.

## Release gates

Separate demo branding and data from any real customer environment. Demonstrate measured controls and reconciled sandbox behavior before considering a limited launch. Obtain the required organizational, legal, compliance, privacy, provider and security approvals rather than treating this checklist or the generated code as approval.
