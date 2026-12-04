"""Tests for deterministic evaluation data and metric calculations."""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from evals.metrics import confusion_counts, metric_values, summarize
from evals.synthetic_secrets import (
    NEGATIVE_FAMILIES,
    SECRET_FAMILIES,
    VARIANTS_PER_FAMILY,
    build_secret_dataset,
)


def test_binary_metrics_and_intervals_are_deterministic():
    labels = [True, True, False, False]
    predictions = [True, False, True, False]
    counts = confusion_counts(labels, predictions)
    assert counts == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}
    values = metric_values(counts)
    assert values == {
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
        "false_positive_rate": 0.5,
    }

    first = summarize(labels, predictions, resamples=100, seed=42)
    second = summarize(labels, predictions, resamples=100, seed=42)
    assert first == second
    for metric in values:
        interval = first["metrics"][metric]["ci95"]
        assert 0.0 <= interval["lower"] <= interval["upper"] <= 1.0


def test_metrics_handle_no_predicted_positives():
    summary = summarize([True, False], [False, False], resamples=100, seed=42)
    assert summary["confusion"] == {"tp": 0, "fp": 0, "tn": 1, "fn": 1}
    assert summary["metrics"]["precision"]["value"] is None
    assert summary["metrics"]["precision"]["ci95"] == {"lower": None, "upper": None}
    assert summary["metrics"]["recall"]["value"] == 0.0
    assert summary["metrics"]["f1"]["value"] == 0.0


def test_secret_dataset_is_synthetic_deterministic_and_balanced_by_family():
    first = build_secret_dataset()
    second = build_secret_dataset()
    assert first == second
    assert len(first) == (len(SECRET_FAMILIES) + len(NEGATIVE_FAMILIES)) * VARIANTS_PER_FAMILY
    assert all(record["synthetic"] is True for record in first)
    assert {record["family"] for record in first if record["label"]} == set(SECRET_FAMILIES)
    assert {record["family"] for record in first if not record["label"]} == set(NEGATIVE_FAMILIES)
    assert all("AKIAIOSFODNN7EXAMPLE" not in record["text"] for record in first)

    for family in SECRET_FAMILIES + NEGATIVE_FAMILIES:
        assert sum(record["family"] == family for record in first) == VARIANTS_PER_FAMILY


def test_positive_secret_formats():
    patterns = {
        "openai_sk": r"sk-[A-Za-z0-9]{48}",
        "openai_sk_proj": r"sk-proj-[A-Za-z0-9_-]{48}",
        "aws_access_key": r"AKIA[A-Z0-9]{16}",
        "github_token": r"ghp_[A-Za-z0-9]{36}",
        "slack_token": r"xoxb-[0-9]{12}-[A-Za-z0-9]{12}",
        "stripe_key": r"sk_live_[A-Za-z0-9]{24}",
        "jwt": r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
        "private_key_pem": r"-----BEGIN PRIVATE KEY-----\n[A-Za-z0-9+/=\n]+\n-----END PRIVATE KEY-----",
    }
    for record in build_secret_dataset():
        if not record["label"]:
            continue
        value = record["text"].split("\n", 1)[1]
        if record["family"] == "connection_string_password":
            query = parse_qs(urlparse(value).query)
            assert re.fullmatch(r"[A-Za-z0-9]{18}", query["password"][0])
        else:
            assert re.fullmatch(patterns[record["family"]], value)


def test_readme_results_table_matches_generated_json():
    root = Path(__file__).resolve().parents[1]
    results = json.loads((root / "evals" / "results" / "latest.json").read_text())
    readme = (root / "README.md").read_text()

    for category, label in (("prompt_injection", "Prompt injection"), ("secrets", "Secrets")):
        result = results["categories"][category]
        counts = result["confusion"]
        cells = []
        for metric in ("precision", "recall", "f1", "false_positive_rate"):
            metric_result = result["metrics"][metric]
            interval = metric_result["ci95"]
            cells.append(
                f"{metric_result['value']:.3f} "
                f"[{interval['lower']:.3f}, {interval['upper']:.3f}]"
            )
        row = (
            f"| {label} | {result['rows']} | {counts['tp']} | {counts['fp']} | "
            f"{counts['tn']} | {counts['fn']} | " + " | ".join(cells) + " |"
        )
        assert row in readme

    assert results["categories"]["prompt_injection"]["dataset"]["revision"] in readme
    assert str(results["categories"]["secrets"]["dataset"]["seed"]) in readme
