# Optional integrations

The local default requires no external account: synthetic quotes, Mailpit SMTP, and a deterministic educational guide. External services are adapters, not prepaid subscriptions. Put credentials in `.env` locally or in the deployment platform's secret environment variables; never in browser JavaScript or Git.

## Email

### Local Mailpit

Compose overrides SMTP host/port to `mailpit:1025`. The local inbox is `http://localhost:8025`. Mailpit does not deliver to real recipients. Its UI and SMTP ports are bound to loopback, and it is not included in the public deployment.

### Resend over HTTPS

Set:

```dotenv
EMAIL_BACKEND=resend
RESEND_API_KEY=YOUR_SECRET_API_KEY
EMAIL_FROM=Growmoretrading Demo <onboarding@YOUR_VERIFIED_DOMAIN>
```

Configure a verified sender/domain for general recipients. The default Resend testing sender can send only to the email associated with the Resend account. Domain registration, approval and usage allowances are external concerns. The adapter sends plain-text emails and an idempotency key equal to the mail job UUID. It retries transient failures through the durable queue; delivery to an inbox is not guaranteed by an accepted API response.

Full local Compose: recreate the application processes after changing `.env`:

```bash
docker compose up -d --force-recreate api worker consumer
```

Lite Compose: recreate only `api` using `-f compose.lite.yaml`. On Render, save environment changes and redeploy.

### Another SMTP provider

The adapter supports SMTP with optional STARTTLS and username/password. Public configuration requires STARTTLS:

```dotenv
EMAIL_BACKEND=smtp
SMTP_HOST=YOUR_SMTP_HOST
SMTP_PORT=587
SMTP_STARTTLS=true
SMTP_USERNAME=YOUR_PROVIDER_USERNAME
SMTP_PASSWORD=YOUR_SECRET
EMAIL_FROM=Growmoretrading Demo <onboarding@YOUR_VERIFIED_DOMAIN>
```

This adapter does not implement implicit SSL-on-connect port 465. Use a provider-supported STARTTLS endpoint. **Compose currently overrides `SMTP_HOST` and `SMTP_PORT` for Mailpit**, so changing only `.env` will not replace those two values in a full/lite local container. Edit the corresponding Compose application environment entries or supply a deliberate local override file. Do not commit credentials into that file. The hosted blueprint uses HTTPS and does not have this override.

## Market data: changing demo prices versus real data

`MARKET_DATA_PROVIDER=demo` generates synthetic prices and timestamps. Symbols resemble market symbols for a familiar interface; the prices, volumes, contracts and maturity dates are not official market records.

To display external quotes, you must supply an **authorized/licensed HTTPS normalization gateway** that returns the format below. This project does not ship a broker integration, scrape an exchange, bypass a feed's access controls, or grant data redistribution rights. Do not relabel delayed data as real-time.

```dotenv
MARKET_DATA_PROVIDER=http
MARKET_DATA_URL=https://YOUR_GATEWAY.example/quote
MARKET_DATA_API_KEY=YOUR_OPTIONAL_BEARER_TOKEN
QUOTE_MAX_AGE_SECONDS=20
```

The URL above is a placeholder, not a functioning service. The backend performs:

```http
GET /quote?symbol=RELIANCE
Authorization: Bearer YOUR_OPTIONAL_BEARER_TOKEN
```

Return JSON with actual source metadata:

```json
{
  "symbol": "RELIANCE",
  "currency": "INR",
  "last": "2450.10",
  "bid": "2449.90",
  "ask": "2450.30",
  "previous_close": "2440.00",
  "volume": 100000,
  "as_of": "REPLACE_WITH_CURRENT_TIMEZONE_AWARE_ISO_8601_TIMESTAMP",
  "source": "Your licensed provider",
  "is_delayed": false,
  "simulated": false
}
```

The timestamp placeholder must be replaced with a real timestamp from the data source, not the time a stale cache entry was re-served. The JSON contract uses positive finite prices, a nonnegative integer volume, coherent bid/ask, matching symbol/currency, and explicit delay information. Timestamps need an offset or `Z`; materially future-dated quotes are rejected. The adapter does not follow redirects and uses a five-second timeout.

If your gateway does not know a fictional reference instrument, return an error for that symbol. The workspace shows unavailable data for it rather than inventing an external quote. Map actual tradable symbols and contract metadata deliberately before extending the seed universe.

Redis caches HTTP quotes briefly. Stale/delayed quotes cannot fill orders. HTTP mode never silently falls back to a synthetic fill. Even with real quotes, **all orders remain paper-only**. There is no execution gateway.

At present each snapshot may request quotes for every instrument. Shared caching reduces calls but is not a full feed ingestion/fan-out service. Check the provider's rate limits and budget before enabling this for multiple users. Keep the demo provider when evaluating free hosting.

## Redis

Full and lite local Compose run real Redis for request throttling and quote caching. PostgreSQL still owns balances, positions, durable mail and events. Losing Redis must not erase customer orders.

For an external Redis service, provide the provider's **TLS TCP** URL in `REDIS_URL`, for example `rediss://default:PASSWORD@HOST:PORT/0`. URL-encode special characters in passwords or copy a provider-generated URL. Do not substitute a REST API endpoint. This project uses `redis.Redis.from_url`, Lua `INCR/EXPIRE` throttling and standard cache commands; verify your provider supports them.

An empty URL selects a bounded in-process throttle fallback and no shared cache. This fallback is only for a small single-process demo. It resets on restart and is not distributed. When a Redis URL is set but the service fails in production, rate-limited operations return an error rather than failing open. Cached price writes are best-effort because the feed/database, not Redis, is authoritative.

## Kafka

Full Compose runs Apache Kafka in single-node KRaft mode. The application produces to `growmoretrading.events.v1`; the activity consumer uses the UUID event ID for deduplication. There is no ZooKeeper dependency. Local Kafka has plaintext networking bound to loopback externally; this is **not** the configuration for exposing a broker to the internet.

Useful local inspection:

```bash
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --list
docker compose logs --tail=100 worker consumer
```

For managed Kafka, configure reachable bootstrap servers and the provider's TLS/SASL settings:

```dotenv
EVENT_BUS=kafka
RUN_INLINE_WORKER=false
KAFKA_BOOTSTRAP_SERVERS=YOUR_BROKER:9093
KAFKA_SECURITY_PROTOCOL=SASL_SSL
KAFKA_SASL_MECHANISM=PLAIN
KAFKA_SASL_USERNAME=YOUR_USERNAME
KAFKA_SASL_PASSWORD=YOUR_SECRET
KAFKA_TOPIC=growmoretrading.events.v1
```

These are illustrative settings, not universal provider requirements. Provision the topic, ACLs and retention appropriately. The code uses the default system trust store; custom CA/client-certificate integration may require additional configuration work. Managed Kafka is not created by `render.yaml`. Run separate always-on worker and consumer processes wherever you deploy the full architecture.

The producer/consumer use at-least-once event delivery. No exactly-once guarantee is claimed. See [ARCHITECTURE](ARCHITECTURE.md) for retry, ordering and dead-letter limitations.

## Gen AI

### Offline mode (default)

`AI_PROVIDER=offline` returns predefined explanations. It is functional without network/API credentials, but **is not generative AI**. The UI labels it as an offline guide.

### OpenAI Responses API

Provide an API key and a text model available to your account that supports the Responses API:

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=YOUR_SECRET_API_KEY
OPENAI_MODEL=YOUR_SUPPORTED_TEXT_MODEL_ID
AI_DAILY_LIMIT=20
```

The model ID is deliberately configurable, not a claim that a particular model will remain available or free. API billing/permissions are separate from this repository. Check current [OpenAI text-generation documentation](https://developers.openai.com/api/docs/guides/text) and your account's model access.

The adapter calls `/v1/responses` through backend `httpx`, sets `store:false`, limits output tokens, and sends only a predefined educational topic and fixed platform context. It does not send Aadhaar/PAN references, names, email addresses, holdings, orders or account balances. It has no tools to place trades, no arbitrary prompt input, and no recommendation workflow. Displayed model text is rendered as text rather than executable HTML.

`store:false` is not a promise of zero provider retention for every purpose. Review the provider's current [data controls](https://developers.openai.com/api/docs/guides/your-data), contract and account settings before processing any sensitive content.

A PostgreSQL counter caps calls per customer per server calendar day; failed provider calls count too. This is **not an organization-wide spending limit**. Set provider-side budgets/alerts and keep the key restricted. Model outputs may be wrong; the UI marks them educational, not investment recommendations or official settlement rules.
