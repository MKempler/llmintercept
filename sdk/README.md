# Python SDK

The `aifirewall` package provides clients for the gateway's OpenAI, Anthropic, and Google-compatible routes.

Install from the repository root:

```bash
python3 -m venv venv
venv/bin/pip install -e .
```

```python
from aifirewall import OpenAI

client = OpenAI(
    api_key="your-openai-key",
    firewall_url="http://localhost:8000",
)

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello"}],
)
```

The OpenAI client wraps the official OpenAI Python client. The Anthropic and Google clients use `httpx` directly and return dictionaries rather than provider SDK response objects.

See [the SDK guide](../docs/SDK.md) for demo-mode and provider examples. The clients were verified against the local demo gateway; live provider forwarding was not part of that verification.
