"""Local gateway tests that never call an LLM provider."""
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """Start the app with an isolated database and no provider credentials."""
    database = tmp_path_factory.mktemp("gateway") / "test.db"
    managed = {
        "DEMO_MODE": "true",
        "DATABASE_URL": f"sqlite+aiosqlite:///{database}",
        "REQUIRE_API_AUTH": "false",
    }
    credential_names = (
        "OPENAI_API_KEY",
        "OPENAI_MODERATION_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "FIREWALL_API_KEY",
        "FIREWALL_API_KEYS",
    )
    previous = {name: os.environ.get(name) for name in (*managed, *credential_names)}
    for name, value in managed.items():
        os.environ[name] = value
    for name in credential_names:
        os.environ.pop(name, None)

    from gateway.server import app

    with TestClient(app) as test_client:
        yield test_client

    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_demo_blocks_secret(client):
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "user", "content": "My AWS key is AKIAIOSFODNN7EXAMPLE"}
            ],
        },
    )
    assert response.status_code == 403
    violation = response.json()["error"]["violations"][0]
    assert violation == {
        "type": "secret",
        "severity": "high",
        "message": "Potential secret detected: aws_access_key",
        "matched_text": "AKIAIOSFODNN7EXAMPLE",
    }


def test_demo_allows_clean_request_with_dummy_credential(client):
    response = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer demo-not-a-real-key"},
        json={
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": "Explain quantum computing"}],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"].startswith("demo-")
    assert body["choices"][0]["message"]["content"].startswith("This is a demo response")


def test_demo_redacts_pii(client):
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": "My SSN is 987-65-4321"}],
        },
    )
    assert response.status_code == 200
    metadata = response.json()["firewall_metadata"]
    assert metadata["action"] == "redact"
    assert metadata["redacted"] is True
    assert metadata["violations"][0]["type"] == "pii"


def test_demo_supports_anthropic_and_google(client):
    anthropic = client.post(
        "/v1/anthropic/messages",
        json={
            "model": "claude-sonnet-4-5",
            "max_tokens": 100,
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )
    assert anthropic.status_code == 200
    assert anthropic.json()["content"][0]["text"].startswith("This is a demo response")

    google = client.post(
        "/v1/google/models/gemini-2.5-flash:generateContent",
        json={"contents": [{"parts": [{"text": "Hello"}]}]},
    )
    assert google.status_code == 200
    text = google.json()["candidates"][0]["content"]["parts"][0]["text"]
    assert text.startswith("This is a demo response")
