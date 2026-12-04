"""Binary classification metrics with Wilson and bootstrap intervals."""
import math
import random
from typing import Iterable


def confusion_counts(labels: Iterable[bool], predictions: Iterable[bool]) -> dict:
    """Return true-positive, false-positive, true-negative, and false-negative counts."""
    label_list = list(labels)
    prediction_list = list(predictions)
    if len(label_list) != len(prediction_list):
        raise ValueError("labels and predictions must have the same length")
    pairs = list(zip(label_list, prediction_list))
    return {
        "tp": sum(1 for label, predicted in pairs if label and predicted),
        "fp": sum(1 for label, predicted in pairs if not label and predicted),
        "tn": sum(1 for label, predicted in pairs if not label and not predicted),
        "fn": sum(1 for label, predicted in pairs if label and not predicted),
    }


def metric_values(counts: dict) -> dict:
    """Calculate metrics, using None when a denominator is zero."""
    tp, fp, tn, fn = (counts[key] for key in ("tp", "fp", "tn", "fn"))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    if precision is None or recall is None:
        # With positive rows but no predicted positives, recall and F1 are zero.
        f1 = 0.0 if recall == 0.0 else None
    else:
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    false_positive_rate = fp / (fp + tn) if fp + tn else None
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": false_positive_rate,
    }


def wilson_interval(successes: int, trials: int, z: float = 1.959963984540054) -> dict:
    """Return a 95 percent Wilson score interval for a binomial proportion."""
    if trials == 0:
        return {"lower": None, "upper": None}
    proportion = successes / trials
    z_squared = z * z
    denominator = 1 + z_squared / trials
    center = (proportion + z_squared / (2 * trials)) / denominator
    margin = z * math.sqrt(
        proportion * (1 - proportion) / trials + z_squared / (4 * trials * trials)
    ) / denominator
    return {
        "lower": 0.0 if successes == 0 else max(0.0, center - margin),
        "upper": 1.0 if successes == trials else min(1.0, center + margin),
    }


def _percentile(values: list[float], probability: float) -> float:
    """Return a linearly interpolated percentile."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarize(
    labels: list[bool],
    predictions: list[bool],
    *,
    resamples: int = 2000,
    seed: int = 20251204,
) -> dict:
    """Return counts, point estimates, Wilson CIs, and a bootstrap F1 CI."""
    if len(labels) != len(predictions):
        raise ValueError("labels and predictions must have the same length")
    if not labels:
        raise ValueError("at least one row is required")
    if resamples < 1:
        raise ValueError("resamples must be positive")

    counts = confusion_counts(labels, predictions)
    point_estimates = metric_values(counts)
    rng = random.Random(seed)
    f1_samples = []
    row_count = len(labels)

    for _ in range(resamples):
        indices = [rng.randrange(row_count) for _ in range(row_count)]
        resampled_counts = confusion_counts(
            [labels[index] for index in indices],
            [predictions[index] for index in indices],
        )
        f1 = metric_values(resampled_counts)["f1"]
        if f1 is not None:
            f1_samples.append(f1)

    proportion_denominators = {
        "precision": (counts["tp"], counts["tp"] + counts["fp"]),
        "recall": (counts["tp"], counts["tp"] + counts["fn"]),
        "false_positive_rate": (counts["fp"], counts["fp"] + counts["tn"]),
    }
    metrics = {}
    for name, value in point_estimates.items():
        if name == "f1":
            interval = {
                "lower": _percentile(f1_samples, 0.025) if f1_samples else None,
                "upper": _percentile(f1_samples, 0.975) if f1_samples else None,
            }
            details = {
                "method": "nonparametric percentile bootstrap",
                "bootstrap_valid_samples": len(f1_samples),
            }
        else:
            successes, trials = proportion_denominators[name]
            interval = wilson_interval(successes, trials)
            details = {"method": "Wilson score", "trials": trials}
        metrics[name] = {"value": value, "ci95": interval, **details}

    return {
        "rows": row_count,
        "positive_rows": sum(labels),
        "negative_rows": row_count - sum(labels),
        "confusion": counts,
        "metrics": metrics,
        "intervals": {
            "precision_recall_fpr": "Wilson score",
            "f1": "nonparametric percentile bootstrap over rows",
            "resamples": resamples,
            "seed": seed,
            "confidence_level": 0.95,
        },
    }
