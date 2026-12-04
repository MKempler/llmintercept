# Python SDK

The SDK is the `aifirewall` package in this repository. Install it from the repository root:

```bash
python3 -m venv venv
venv/bin/pip install -e .
```

There is no verified PyPI release associated with this repository, so the examples use a source install.

## Local demo

Start the gateway with `./run_local.sh`, which sets `DEMO_MODE=true`. The SDK constructors require a nonempty provider key, but the demo gateway ignores it and never calls a provider.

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

A request containing `AKIAIOSFODNN7EXAMPLE` returns HTTP 403. The OpenAI client raises `openai.APIError` for that response.

## Provider examples

### OpenAI

```python
import os
from aifirewall import OpenAI

client = OpenAI(
    api_key=os.environ["OPENAI_API_KEY"],
    firewall_url=os.getenv("FIREWALL_URL", "http://localhost:8000"),
    firewall_api_key=os.getenv("FIREWALL_API_KEY"),
)

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello"}],
)
```

This class wraps the official OpenAI Python client and exposes its `chat` interface. Other attributes are delegated to that client.

### Anthropic

```python
import os
from aifirewall import Anthropic

client = Anthropic(
    api_key=os.environ["ANTHROPIC_API_KEY"],
    firewall_url=os.getenv("FIREWALL_URL", "http://localhost:8000"),
)

response = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=100,
    messages=[{"role": "user", "content": "Hello"}],
)
print(response["content"][0]["text"])
```

### Google

```python
import os
from aifirewall import Google

client = Google(
    api_key=os.environ["GOOGLE_API_KEY"],
    firewall_url=os.getenv("FIREWALL_URL", "http://localhost:8000"),
)

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[{"parts": [{"text": "Hello"}]}],
)
print(response["candidates"][0]["content"]["parts"][0]["text"])
```

The Anthropic and Google wrappers use `httpx` directly, return dictionaries, and are not drop-in replacements for the official provider SDKs. Their current request methods are synchronous. All three clients were exercised against the local demo gateway; live provider calls were not tested.

## Errors

- HTTP 403 means a policy blocked the request.
- HTTP 401 means the selected provider credential is missing when demo mode is off.
- HTTP 502 indicates an upstream connection or provider error.
- Anthropic and Google responses pass through `httpx.Response.raise_for_status()`.
- OpenAI responses use the official client's exception types.

## Direct HTTP routes

| Provider | Gateway route | Credential |
| --- | --- | --- |
| OpenAI | `POST /v1/chat/completions` | `Authorization: Bearer ...` |
| Anthropic | `POST /v1/anthropic/messages` | `x-api-key: ...` |
| Google | `POST /v1/google/models/{model}:generateContent` | `Authorization: Bearer ...` or `?key=...` |

`FIREWALL_URL` sets the default gateway URL. `FIREWALL_API_KEY` is sent as `X-API-Key` for gateway user identification when supplied.
