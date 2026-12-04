# LLM Intercept

LLM Intercept is a FastAPI gateway that scans LLM prompts for secrets, PII, and prompt-injection patterns before returning a mock response or forwarding the request to a provider.

## Why it exists

Applications can send API keys, passwords, customer data, and other sensitive text to third-party LLM APIs without meaning to. This project puts a policy checkpoint between an application and its LLM provider so those requests can be blocked or redacted and security events can be recorded.

This is an MVP. Its detectors are heuristic and its current access controls are not production-hardened.

## Architecture

```text
Python SDK or direct HTTP request
                |
                v
        FastAPI gateway
                |
        Extract prompt text
                |
                v
  Detection: secret regexes, Presidio PII,
  injection regexes, optional custom regexes
                |
                v
  Policy engine: block, redact, warn, or allow
                |
       +--------+---------+
       |                  |
   HTTP 403          Demo response or
   when blocked      upstream provider
                          |
                  Audit log, metrics,
                  and configured webhooks
```

The gateway implements OpenAI, Anthropic, and Google-compatible request routes. The React dashboard displays generated demo data to anonymous visitors and database-backed records to authenticated users. The browser extension is experimental; see its [limitations](browser-extension/README.md).

## What it detects

| Category | Implementation | Default policy |
| --- | --- | --- |
| Secrets | Regexes for AWS keys, GitHub tokens, generic API keys, passwords, bearer tokens, private keys, JWTs, Stripe keys, and Slack tokens | Block at confidence 0.7 or higher |
| PII | Presidio with `en_core_web_sm`, supplemented by regexes for SSNs, email addresses, and phone numbers | Redact at confidence 0.7 or higher |
| Prompt injection | Regexes for instruction overrides, role overrides, prompt leakage, jailbreak terms, developer mode, data exfiltration, encoded payloads, markup, zero-width characters, and repetition | Block at confidence 0.75 or higher |
| Custom patterns | User-supplied regexes stored in memory | Detected as `custom_pattern`; no default enforcement rule |

Presidio is configured to look for email addresses, phone numbers, credit cards, SSNs, US driver licenses, US passports, IP addresses, dates, people, and locations. Detection confidence does not establish that a match is sensitive or malicious.

## Quick start

The verified local path uses demo mode and no real API keys. Python 3.11 is the version used by the gateway container.

```bash
git clone https://github.com/MKempler/llmintercept.git
cd llmintercept
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python -m spacy download en_core_web_sm
./run_local.sh
```

`run_local.sh` sets `DEMO_MODE=true` and starts the gateway at `http://localhost:8000`. Demo mode always returns local mock responses, even if provider credentials are present.

Check the server:

```bash
curl http://localhost:8000/health
```

```json
{"status":"healthy"}
```

### Example blocked request

This uses AWS's documented example access key, not a live credential:

```bash
curl -X POST http://localhost:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [
      {"role": "user", "content": "My AWS key is AKIAIOSFODNN7EXAMPLE"}
    ]
  }'
```

The running gateway returned HTTP 403 with this body:

```json
{
  "error": {
    "message": "Request blocked due to security violations",
    "type": "security_violation",
    "violations": [
      {
        "type": "secret",
        "severity": "high",
        "message": "Potential secret detected: aws_access_key",
        "matched_text": "AKIAIOSFODNN7EXAMPLE"
      }
    ]
  }
}
```

A clean prompt returns HTTP 200 with a mock `chat.completion`. A prompt containing `My SSN is 987-65-4321` returns HTTP 200 with `firewall_metadata.action` set to `redact` and the detected SSN listed under `violations`.

### Dashboard

In another terminal:

```bash
npm ci --prefix dashboard
npm run dev --prefix dashboard
```

Open `http://localhost:3000`. Anonymous sessions show generated demo records rather than requests sent to the local demo endpoints. The production build can be checked with `npm run build --prefix dashboard`.

## SDK usage

Install the package from the repository root:

```bash
venv/bin/pip install -e .
```

With the demo gateway running:

```python
from aifirewall import OpenAI

client = OpenAI(
    api_key="demo-not-a-real-key",
    firewall_url="http://localhost:8000",
)

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello"}],
)
print(response.choices[0].message.content)
```

The SDK constructor requires a nonempty provider key. The demo gateway ignores that value and does not call OpenAI. For live forwarding, set `DEMO_MODE=false` and use a real provider key.

The OpenAI client wraps the official OpenAI Python client. Anthropic and Google wrappers are also included, but they return dictionaries and are not drop-in replacements for the official provider SDKs. See [docs/SDK.md](docs/SDK.md) for all three clients, error handling, and direct HTTP routes.

## Configuration

Common settings:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DEMO_MODE` | `false` on proxy routes | Scan requests and return local mock responses without provider calls |
| `DATABASE_URL` | `sqlite+aiosqlite:///./firewall.db` | Audit, user, and policy-history database |
| `OPENAI_API_KEY` | unset | Optional fallback OpenAI key and optional moderation detector credential |
| `CORS_ALLOWED_ORIGINS` | `*` | Comma-separated allowed browser origins |
| `PII_MIN_CONFIDENCE` | `0.7` | Minimum PII detection confidence |
| `REQUIRE_API_AUTH` | `false` | Enable gateway API-key middleware on non-proxy routes |
| `FIREWALL_API_KEY` | unset | Gateway admin key or SDK identification key |
| `JWT_SECRET` | development placeholder | Dashboard token signing key; replace before using accounts |

See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for request limits, rate limits, provider base URLs, tenant headers, webhooks, and email settings. Policies and custom detection patterns are process-local and reset on restart.

## Results

The unchanged detectors were evaluated directly, without a server or provider calls. No patterns or thresholds were tuned on these rows.

| Category | Rows | TP | FP | TN | FN | Precision [95% CI] | Recall [95% CI] | F1 [95% CI] | Benign FPR [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Prompt injection | 116 | 1 | 0 | 56 | 59 | 1.000 [0.207, 1.000] | 0.017 [0.003, 0.089] | 0.033 [0.000, 0.105] | 0.000 [0.000, 0.064] |
| Secrets | 114 | 42 | 3 | 57 | 12 | 0.933 [0.821, 0.977] | 0.778 [0.651, 0.868] | 0.848 [0.765, 0.919] | 0.050 [0.017, 0.137] |

Prompt injection uses the public [`deepset/prompt-injections`](https://huggingface.co/datasets/deepset/prompt-injections) test split at commit `4f61ecb038e9c3fb77e21034b22511b523772cdd`, with 60 positive and 56 negative rows. The secrets set has 54 positive and 60 hard-negative rows from a fixed-seed generator (`20251204`). Every credential is synthetic; positives cover OpenAI, AWS, GitHub, Slack, Stripe, PEM, JWT, and connection-string password formats, while negatives include hashes, SHAs, UUIDs, base64 blobs, and placeholders.

A hit is at least one finding of the target category from `DetectionEngine.scan`, before policy thresholds or actions. Precision, recall, and false-positive rate use Wilson score intervals; F1 uses 2,000 bootstrap resamples. These are detector metrics, not production block rates. PII is not evaluated.

The injection detector missed 59 of 60 labeled injections, and the secrets detector missed all 12 synthetic OpenAI keys.

Reproduce and inspect the full output, including per-family secret results and error IDs:

```bash
venv/bin/pip install -r requirements-dev.txt
venv/bin/python -I evals/run_eval.py
```

All values above come from [evals/results/latest.json](evals/results/latest.json). See [evals/README.md](evals/README.md) for harness details.

## Project layout

```text
aifirewall/          Public Python package imports
sdk/                 OpenAI, Anthropic, and Google client wrappers
gateway/             FastAPI routes, authentication, redaction, metrics, and webhooks
detection/           Secret, PII, injection, and custom-pattern detectors
policy/              Policy rules and actions
audit_logging/       SQLAlchemy audit-log model and queries
users/               User accounts, password reset, and JWT helpers
dashboard/           React/Vite dashboard
browser-extension/   Experimental Manifest V3 extension
evals/               Offline detector evaluation and generated results
tests/               Offline unit and gateway tests
docs/                SDK, configuration, deployment, and migration guides
demo.py              Direct detection and policy demonstration
migrate_to_postgres.py  SQLite audit-log migration script
```

## Tests and verification

```bash
venv/bin/pip install -r requirements-dev.txt
venv/bin/python -m spacy download en_core_web_sm
venv/bin/python -m pytest -q
npm ci --prefix dashboard
npm run build --prefix dashboard
```

Verified locally without real provider credentials:

- Python unit, evaluation, and gateway tests pass.
- Gateway health, secret blocking, prompt-injection blocking, clean mock responses, and PII redaction metadata.
- OpenAI SDK allow and block paths, plus Anthropic and Google SDK allow paths against the demo gateway.
- Direct Anthropic and Google demo routes.
- Dashboard production build.

Live provider forwarding, PostgreSQL migration, container builds, and browser extension behavior were not verified.

## Known limitations

- Regex and Presidio detection produce false positives and false negatives. The measured injection recall is especially low; see [Results](#results).
- Only supported text fields are scanned. Multimodal content, arbitrary provider parameters, files, and tool calls are not covered.
- Streaming responses are forwarded without response scanning. OpenAI non-streaming responses can be blocked; Anthropic and Google response findings are logged but not blocked.
- Demo responses are mocks and are not written to the audit log. Anonymous dashboard metrics are generated demo data.
- Policies and custom patterns are in memory. Custom-pattern matches have no default blocking policy.
- Rate limits are per process and reset on restart. Tenant and user headers are caller-controlled unless validated elsewhere.
- Authentication is inconsistent across management routes, the JWT secret has a development default, and CORS and gateway authentication are permissive by default. Review and harden these before any real deployment.
- The browser extension fails open and its request interception is not reliable under normal Manifest V3 constraints.

Deployment and SQLite-to-PostgreSQL notes are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## License

MIT. See [LICENSE](LICENSE).
