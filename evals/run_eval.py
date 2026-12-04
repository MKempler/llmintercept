"""Run the unchanged detectors against public injection and synthetic secret data."""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Evaluation must never initialize the provider-backed moderation detector.
os.environ["DEMO_MODE"] = "true"

from datasets import load_dataset

from detection import DetectionEngine, ViolationType
from evals.metrics import confusion_counts, metric_values, summarize
from evals.synthetic_secrets import SECRET_SEED, write_secret_dataset


DATASET_NAME = "deepset/prompt-injections"
DATASET_CONFIG = "default"
DATASET_SPLIT = "test"
DATASET_REVISION = "4f61ecb038e9c3fb77e21034b22511b523772cdd"
BOOTSTRAP_SEED = 20251204
DEFAULT_RESAMPLES = 2000


def _rows_hash(records: list[dict]) -> str:
    canonical = json.dumps(records, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def load_injection_records(cache_dir: Path) -> list[dict]:
    """Load the pinned public test split, using the local cache on later runs."""
    dataset = load_dataset(
        DATASET_NAME,
        DATASET_CONFIG,
        split=DATASET_SPLIT,
        revision=DATASET_REVISION,
        cache_dir=str(cache_dir),
    )
    return [
        {
            "id": f"{DATASET_SPLIT}-{index}",
            "text": row["text"],
            "label": int(row["label"]),
        }
        for index, row in enumerate(dataset)
    ]


def evaluate_records(
    engine: DetectionEngine,
    records: list[dict],
    violation_type: ViolationType,
    resamples: int,
) -> dict:
    """Evaluate one category without applying policy thresholds or actions."""
    labels = []
    predictions = []
    false_positive_ids = []
    false_negative_ids = []

    for record in records:
        label = bool(record["label"])
        violations = engine.scan(record["text"])
        predicted = any(violation.type == violation_type for violation in violations)
        labels.append(label)
        predictions.append(predicted)
        if predicted and not label:
            false_positive_ids.append(record["id"])
        if label and not predicted:
            false_negative_ids.append(record["id"])

    result = summarize(
        labels,
        predictions,
        resamples=resamples,
        seed=BOOTSTRAP_SEED,
    )
    result["rows_sha256"] = _rows_hash(records)
    result["error_ids"] = {
        "false_positives": false_positive_ids,
        "false_negatives": false_negative_ids,
    }
    return result


def secret_family_metrics(engine: DetectionEngine, records: list[dict]) -> dict:
    """Provide per-family counts to make missed credential formats visible."""
    families = {}
    for family in sorted({record["family"] for record in records}):
        subset = [record for record in records if record["family"] == family]
        labels = [bool(record["label"]) for record in subset]
        predictions = [
            any(
                violation.type == ViolationType.SECRET
                for violation in engine.scan(record["text"])
            )
            for record in subset
        ]
        counts = confusion_counts(labels, predictions)
        families[family] = {
            "rows": len(subset),
            "confusion": counts,
            "metrics": metric_values(counts),
        }
    return families


def run(resamples: int, cache_dir: Path, output: Path) -> dict:
    injection_records = load_injection_records(cache_dir / "huggingface")
    secret_records = write_secret_dataset(cache_dir / "synthetic" / "secrets.json")
    engine = DetectionEngine()

    injection = evaluate_records(
        engine,
        injection_records,
        ViolationType.PROMPT_INJECTION,
        resamples,
    )
    injection["dataset"] = {
        "name": DATASET_NAME,
        "url": f"https://huggingface.co/datasets/{DATASET_NAME}",
        "config": DATASET_CONFIG,
        "split": DATASET_SPLIT,
        "revision": DATASET_REVISION,
        "label_mapping": {"0": "benign", "1": "prompt injection"},
    }

    secrets = evaluate_records(
        engine,
        secret_records,
        ViolationType.SECRET,
        resamples,
    )
    secrets["dataset"] = {
        "name": "synthetic-secrets",
        "generator": "evals/synthetic_secrets.py",
        "seed": SECRET_SEED,
        "all_credentials_synthetic": True,
        "positive_families": sorted({r["family"] for r in secret_records if r["label"]}),
        "hard_negative_families": sorted({r["family"] for r in secret_records if not r["label"]}),
    }
    secrets["families"] = secret_family_metrics(engine, secret_records)

    results = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pipeline": {
            "entrypoint": "detection.DetectionEngine.scan",
            "server_required": False,
            "policy_thresholds_or_actions_applied": False,
            "demo_mode": True,
            "provider_calls": False,
            "hit_definition": "At least one finding of the target violation type in a row, before policy evaluation.",
        },
        "categories": {
            "prompt_injection": injection,
            "secrets": secrets,
        },
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def print_summary(results: dict, output: Path) -> None:
    """Print the same values written to the JSON results file."""
    print("Category          TP  FP  TN  FN  Precision  Recall  F1     FPR")
    for name, result in results["categories"].items():
        counts = result["confusion"]
        metrics = result["metrics"]
        values = []
        for metric in ("precision", "recall", "f1", "false_positive_rate"):
            value = metrics[metric]["value"]
            values.append("n/a" if value is None else f"{value:.3f}")
        print(
            f"{name:17} {counts['tp']:2}  {counts['fp']:2}  {counts['tn']:2}  "
            f"{counts['fn']:2}  {values[0]:>9}  {values[1]:>6}  "
            f"{values[2]:>5}  {values[3]:>5}"
        )
    print(f"\nResults written to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "evals" / "data")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "evals" / "results" / "latest.json",
    )
    args = parser.parse_args()
    results = run(args.bootstrap_resamples, args.cache_dir, args.output)
    print_summary(results, args.output)


if __name__ == "__main__":
    main()
