"""Normalizes raw model scores to a unified 0-1 scale using harmless validation logins only.

A score of 0.0 is at or below the lowest harmless validation score. Scores inside the harmless
range are linearly interpolated along their empirical CDF up to N / (N + 1). Scores above the
largest harmless validation score rise smoothly toward 1.0 without collapsing into flat ties.
"""

import json
import math
from pathlib import Path

from generator.dataset import write_text
from models.base import SAVED_FOLDER, SCORE_DIGITS

CALIBRATION_FILE = SAVED_FOLDER / "calibration.json"


def _empirical_cdf(sorted_scores, spread, value):
    """Map one raw score to [0.0, 1.0] using the sorted harmless reference distribution."""
    n = len(sorted_scores)
    if n == 0:
        return 0.5
    low, high = sorted_scores[0], sorted_scores[-1]
    if value <= low:
        return 0.0
    base_top = n / (n + 1)
    if value > high:
        excess = (value - high) / max(spread, 1e-6)
        return base_top + (1.0 - base_top) * (1.0 - math.exp(-excess))

    # Binary search for the right insertion index so ties stay monotonic.
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_scores[mid] < value:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return 0.0
    left = sorted_scores[lo - 1]
    right = sorted_scores[lo]
    if right == left:
        # Count all equal values so ties share their mid-rank position.
        end = lo
        while end < n and sorted_scores[end] == value:
            end += 1
        start = lo - 1
        while start > 0 and sorted_scores[start - 1] == value:
            start -= 1
        rank = 0.5 * (start + end + 1)
        return rank / (n + 1)
    fraction = (value - left) / (right - left)
    return (lo + fraction) / (n + 1)


def _iqr(sorted_scores):
    """Interquartile range (p75 - p25) used to scale the smooth upper tail."""
    n = len(sorted_scores)
    if n < 4:
        return max(sorted_scores[-1] - sorted_scores[0], 1e-6)
    p25 = sorted_scores[n // 4]
    p75 = sorted_scores[(3 * n) // 4]
    return max(p75 - p25, sorted_scores[-1] - sorted_scores[0], 1e-6)


class ScoreCalibrator:
    """Turns raw scores from different models into comparable 0-1 suspicion scores."""

    def __init__(self, references):
        """references maps {model_name: list of harmless validation scores}."""
        self.references = {}
        self.spreads = {}
        for name, values in references.items():
            cleaned = sorted(round(float(v), SCORE_DIGITS) for v in values)
            if not cleaned:
                raise ValueError(f"calibration for {name} needs at least one harmless score")
            self.references[name] = cleaned
            self.spreads[name] = _iqr(cleaned)

    def normalize(self, model_name, raw_score):
        """Return a normalized score in [0.0, 1.0], rounded to SCORE_DIGITS."""
        if model_name not in self.references:
            raise KeyError(f"No calibration reference found for model '{model_name}'")
        score = float(raw_score)
        if not math.isfinite(score):
            raise ValueError(f"Cannot normalize non-finite score {raw_score!r} for {model_name}")
        normalized = _empirical_cdf(self.references[model_name], self.spreads[model_name], score)
        return round(min(max(normalized, 0.0), 1.0), SCORE_DIGITS)

    def normalize_all(self, raw_scores):
        return {name: self.normalize(name, score) for name, score in raw_scores.items()}

    def save(self, path=CALIBRATION_FILE):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"method": "harmless_validation_ecdf", "models": self.references}
        write_text(path, json.dumps(payload, indent=2) + "\n")

    @classmethod
    def load(cls, path=CALIBRATION_FILE):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Calibration file not found: {path}. Run: python -m evaluation.combine_eval")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return cls(payload["models"])

    @classmethod
    def from_thresholds(cls, thresholds):
        """Create a lightweight calibrator for unit tests from {model_name: threshold}.

        Builds a small harmless reference distribution scaled so the threshold sits near 0.95.
        """
        references = {}
        for name, threshold in thresholds.items():
            if threshold <= 0:
                raise ValueError(f"a threshold must be above 0, not {threshold}")
            references[name] = [threshold * i / 19 for i in range(20)]
        return cls(references)


def fit_calibrator(harmless_scores_by_model):
    """Build a ScoreCalibrator from {model_name: list of raw scores on harmless validation logins}."""
    return ScoreCalibrator(harmless_scores_by_model)
