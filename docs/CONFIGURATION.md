# Configuration

Configuration is read from environment variables when the process starts. The gateway does not load `.env` files automatically.

## Core settings

| Variable | Default | Behavior |
| --- | --- | --- |
| `DEMO_MODE` | `false` on proxy routes | When `true`, all three proxy routes scan requests and return local mock responses without calling a provider. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./firewall.db` | SQLAlchemy URL for audit logs, users, and policy history. SQLite and PostgreSQL URLs are supported by the code. |
| `OPENAI_API_KEY` | unset | Optional fallback OpenAI credential when the request has no `Authorization` header. Also enables the optional OpenAI moderation detector. |
| `OPENAI_MODERATION_API_KEY` | unset | Optional credential for the moderation detector. Moderation categories are not a dedicated prompt-injection classifier. |
| `OPENAI_API_BASE` | `https://api.openai.com/v1` | OpenAI upstream URL. |
| `ANTHROPIC_API_BASE` | `https://api.anthropic.com/v1` | Anthropic upstream URL. |
| `GOOGLE_API_BASE` | `https://generativelanguage.googleapis.com/v1beta` | Google upstream URL. |
| `CORS_ALLOWED_ORIGINS` | `*` | Comma-separated browser origins. Restrict this outside local development. |
| `PII_MIN_CONFIDENCE` | `0.7` | Minimum Presidio or regex confidence for PII findings. |

Anthropic and Google do not have server-side fallback keys in the current gateway. Pass their credentials on each request.

## Gateway and user authentication

| Variable | Default | Behavior |
| --- | --- | --- |
| `REQUIRE_API_AUTH` | `false` | Enables API-key middleware for non-`/v1/` routes except a small public path list. |
| `FIREWALL_API_KEY` | unset | One accepted gateway key. The SDK also uses this value for `X-API-Key` user identification. |
| `FIREWALL_API_KEYS` | unset | Comma-separated accepted gateway keys. |
| `JWT_SECRET` | development placeholder | Secret for dashboard access and refresh tokens. Set a unique value before using user accounts. |

The authentication middleware is not consistently integrated with dashboard login and every management route. Do not treat the current defaults as production access control.

## Request and rate limits

| Variable | Default |
| --- | --- |
| `MAX_CONTENT_LENGTH` | `100000` characters |
| `MAX_MESSAGES` | `100` messages |
| `MAX_TOKENS_LIMIT` | `100000` tokens |
| `RATE_LIMIT_PER_MINUTE` | `60` per IP |
| `RATE_LIMIT_PER_HOUR` | `1000` per IP |
| `RATE_LIMIT_PER_MINUTE_PER_KEY` | `300` per presented key |
| `RATE_LIMIT_PER_HOUR_PER_KEY` | `10000` per presented key |

Rate-limit state is stored in process memory. It resets on restart and is not shared between instances. The limiter trusts forwarding headers, so it should only be deployed behind a proxy that sets them correctly.

## Database pooling

For non-SQLite databases, `DB_POOL_SIZE` defaults to `10` and `DB_MAX_OVERFLOW` defaults to `20`. Connections are recycled after one hour.

## Webhooks and alerts

- `WEBHOOK_URLS`: comma-separated destination URLs.
- `WEBHOOK_EVENTS`: comma-separated event names, default `violation,blocked`.
- `WEBHOOK_SECRET`: optional HMAC-SHA256 signing secret.
- `ALERT_WEBHOOK_URL`: optional destination for threshold alerts.

Webhook delivery is awaited by request handling and retries failed deliveries. Configuring an unreachable destination can add latency.

## Tenant context

The gateway reads `X-Tenant-ID`, `X-User-ID`, and `X-App-ID`. Header names and JWT claim names can be changed with `TENANT_ID_HEADER`, `USER_ID_HEADER`, `APP_ID_HEADER`, `JWT_TENANT_CLAIM`, `JWT_USER_CLAIM`, and `JWT_APP_CLAIM`.

These headers are caller-controlled unless an outer authentication layer validates them. They are context labels, not proof of identity.

## Password reset email

`RESET_PASSWORD_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM` configure password-reset email. Without SMTP settings, the endpoint returns the same generic response but does not deliver a reset link.
