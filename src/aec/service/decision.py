"""Combines normalized 0-1 model scores into one risk score and one of four decision levels.

Safety rule: if at least two distinct model families are both above SAFETY_THRESHOLD (0.99, matching
the 1% per-family tail operating point), the combined risk score is raised to at least the
second-highest family score (strictly > 0.99).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from generator.dataset import write_text
from models.base import SAVED_FOLDER, SCORE_DIGITS

DECISIONS = ["allow", "monitor", "extra_verification", "block"]
SAFETY_THRESHOLD = 0.99
THRESHOLDS_FILE = SAVED_FOLDER / "decision_thresholds.json"

DEFAULT_THRESHOLDS = {
    "monitor": 0.78,
    "extra_verification": 0.90,
    "block": 0.96,
}

MODEL_FAMILIES = {
    "isolation_forest": "classical",
    "local_outlier_factor": "classical",
    "gaussian_mixture": "classical",
    "autoencoder": "neural",
    "variational_autoencoder": "neural",
    "compression": "compression",
}


@dataclass(frozen=True)
class DecisionResult:
    risk_score: float
    mean_score: float
    safety_rule_triggered: bool
    decision: str


def family_of(model_name, families=MODEL_FAMILIES):
    """Return the model family name; unknown models default to their own family."""
    return families.get(model_name, model_name)


def combine_scores(normalized_scores, families=MODEL_FAMILIES, safety_threshold=SAFETY_THRESHOLD):
    """Combine {model_name: score_0_to_1} into (risk_score, mean_score, safety_rule_triggered)."""
    if not normalized_scores:
        raise ValueError("at least one model score is required")
    values = [float(v) for v in normalized_scores.values()]
    mean_score = sum(values) / len(values)

    by_family = {}
    for name, value in normalized_scores.items():
        fam = family_of(name, families)
        v = float(value)
        if fam not in by_family or v > by_family[fam]:
            by_family[fam] = v

    top_families = sorted(by_family.values(), reverse=True)
    safety_triggered = False
    risk_score = mean_score
    if len(top_families) >= 2 and top_families[1] > safety_threshold:
        if top_families[1] > mean_score:
            risk_score = top_families[1]
            safety_triggered = True

    return (
        round(min(max(risk_score, 0.0), 1.0), SCORE_DIGITS),
        round(min(max(mean_score, 0.0), 1.0), SCORE_DIGITS),
        safety_triggered,
    )


def validate_thresholds(thresholds):
    required = ("monitor", "extra_verification", "block")
    for key in required:
        if key not in thresholds:
            raise ValueError(f"missing decision threshold '{key}'")
    m, v, b = float(thresholds["monitor"]), float(thresholds["extra_verification"]), float(thresholds["block"])
    if not (0 < m < v < b <= 1.0):
        raise ValueError(f"thresholds must satisfy 0 < monitor < extra_verification < block <= 1, got {thresholds}")
    return {"monitor": m, "extra_verification": v, "block": b}


def load_thresholds(path=THRESHOLDS_FILE):
    path = Path(path)
    if not path.exists():
        return dict(DEFAULT_THRESHOLDS)
    data = json.loads(path.read_text(encoding="utf-8"))
    return validate_thresholds(data)


def save_thresholds(thresholds, path=THRESHOLDS_FILE):
    checked = validate_thresholds(thresholds)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(checked, indent=2) + "\n")
    return checked


def classify(risk_score, thresholds=None):
    """Map a 0-1 risk score to allow, monitor, extra_verification, or block."""
    t = validate_thresholds(thresholds or DEFAULT_THRESHOLDS)
    if risk_score >= t["block"]:
        return "block"
    if risk_score >= t["extra_verification"]:
        return "extra_verification"
    if risk_score >= t["monitor"]:
        return "monitor"
    return "allow"


def decide(normalized_scores, thresholds=None, families=MODEL_FAMILIES, safety_threshold=SAFETY_THRESHOLD):
    """Return DecisionResult(risk_score, mean_score, safety_rule_triggered, decision)."""
    risk_score, mean_score, safety_triggered = combine_scores(normalized_scores, families, safety_threshold)
    decision = classify(risk_score, thresholds)
    return DecisionResult(
        risk_score=risk_score,
        mean_score=mean_score,
        safety_rule_triggered=safety_triggered,
        decision=decision,
    )
