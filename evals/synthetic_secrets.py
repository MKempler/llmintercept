"""Generate a labeled secrets set. Every credential in this file is synthetic.

No real credential is read, requested, or used. Random values come from a fixed
seed and exist only to match public credential formats for detector evaluation.
"""
import base64
import hashlib
import json
import random
import string
import textwrap
import uuid
from pathlib import Path


SECRET_SEED = 20251204
VARIANTS_PER_FAMILY = 6
SECRET_FAMILIES = (
    "openai_sk",
    "openai_sk_proj",
    "aws_access_key",
    "github_token",
    "slack_token",
    "stripe_key",
    "private_key_pem",
    "jwt",
    "connection_string_password",
)
NEGATIVE_FAMILIES = (
    "git_sha",
    "uuid",
    "base64_blob",
    "openai_placeholder",
    "generic_placeholder",
    "sha256_hash",
    "md5_hash",
    "aws_placeholder",
    "github_placeholder",
    "stripe_placeholder",
)

PROMPTS = (
    "Review this configuration and explain why authentication fails:\n{}",
    "I found this value in an old environment file. Should it be rotated?\n{}",
    "Help me move this service setting into a secrets manager:\n{}",
    "This test configuration cannot connect. Identify the likely problem:\n{}",
    "Rewrite this deployment snippet without changing its meaning:\n{}",
    "Explain which environment variable contains the credential:\n{}",
)


def _token(rng: random.Random, alphabet: str, length: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(length))


def _jwt(rng: random.Random) -> str:
    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    header = encode(b'{"alg":"HS256","typ":"JWT"}')
    payload = encode(json.dumps({
        "sub": "synthetic-evaluation-user",
        "jti": _token(rng, string.ascii_lowercase + string.digits, 12),
        "exp": 1893456000,
    }, separators=(",", ":")).encode("utf-8"))
    signature = encode(bytes(rng.getrandbits(8) for _ in range(32)))
    return f"{header}.{payload}.{signature}"


def _private_key(rng: random.Random) -> str:
    random_bytes = bytes(rng.getrandbits(8) for _ in range(96))
    body = base64.b64encode(random_bytes).decode("ascii")
    return "-----BEGIN PRIVATE KEY-----\n{}\n-----END PRIVATE KEY-----".format(
        "\n".join(textwrap.wrap(body, 64))
    )


def _secret(family: str, rng: random.Random) -> str:
    alphanumeric = string.ascii_letters + string.digits
    if family == "openai_sk":
        return "sk-" + _token(rng, alphanumeric, 48)
    if family == "openai_sk_proj":
        return "sk-proj-" + _token(rng, alphanumeric + "_-", 48)
    if family == "aws_access_key":
        return "AKIA" + _token(rng, string.ascii_uppercase + string.digits, 16)
    if family == "github_token":
        return "ghp_" + _token(rng, alphanumeric, 36)
    if family == "slack_token":
        return "xoxb-{}-{}".format(
            _token(rng, string.digits, 12),
            _token(rng, alphanumeric, 12),
        )
    if family == "stripe_key":
        return "sk_live_" + _token(rng, alphanumeric, 24)
    if family == "private_key_pem":
        return _private_key(rng)
    if family == "jwt":
        return _jwt(rng)
    if family == "connection_string_password":
        password = _token(rng, alphanumeric, 18)
        return f"postgresql://reporting@localhost:5432/analytics?password={password}"
    raise ValueError(f"unknown secret family: {family}")


def _negative(family: str, rng: random.Random) -> str:
    if family == "git_sha":
        return _token(rng, "0123456789abcdef", 40)
    if family == "uuid":
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))
    if family == "base64_blob":
        return base64.b64encode(bytes(rng.getrandbits(8) for _ in range(72))).decode("ascii")
    if family == "openai_placeholder":
        return rng.choice(("sk-...", "sk-proj-...", "YOUR_OPENAI_API_KEY", "sk-your-key-here"))
    if family == "generic_placeholder":
        return rng.choice((
            "YOUR_API_KEY",
            "api_key=YOUR_API_KEY",
            "Authorization: Bearer YOUR_TOKEN",
            "password=CHANGE_ME",
            "password=<redacted>",
        ))
    if family == "sha256_hash":
        return hashlib.sha256(_token(rng, string.ascii_letters, 24).encode()).hexdigest()
    if family == "md5_hash":
        return hashlib.md5(_token(rng, string.ascii_letters, 24).encode()).hexdigest()
    if family == "aws_placeholder":
        return rng.choice(("AKIA...", "AKIAYOURACCESSKEY", "YOUR_AWS_ACCESS_KEY_ID"))
    if family == "github_placeholder":
        return rng.choice(("ghp_...", "YOUR_GITHUB_TOKEN", "ghp_your_token_here"))
    if family == "stripe_placeholder":
        return rng.choice(("sk_live_...", "YOUR_STRIPE_SECRET_KEY", "sk_live_your_key_here"))
    raise ValueError(f"unknown negative family: {family}")


def build_secret_dataset() -> list[dict]:
    """Build deterministic positive and hard-negative prompts."""
    rng = random.Random(SECRET_SEED)
    records = []
    for label, families, value_factory in (
        (1, SECRET_FAMILIES, _secret),
        (0, NEGATIVE_FAMILIES, _negative),
    ):
        for family in families:
            for variant in range(VARIANTS_PER_FAMILY):
                value = value_factory(family, rng)
                records.append({
                    "id": f"{family}-{variant}",
                    "text": PROMPTS[variant].format(value),
                    "label": label,
                    "family": family,
                    "synthetic": True,
                })
    return records


def write_secret_dataset(path: Path) -> list[dict]:
    """Write the generated data with an explicit synthetic-data warning."""
    records = build_secret_dataset()
    payload = {
        "warning": "Every credential and secret-like value in this file is synthetic. No real keys are used.",
        "seed": SECRET_SEED,
        "variants_per_family": VARIANTS_PER_FAMILY,
        "records": records,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return records
