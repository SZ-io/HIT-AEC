"""Measures how good suspicion scores are. Only calculations: no files, and nothing about the models.

A score is one number per login, and a higher one is more suspicious.
A login is flagged when its score is above the threshold.
"""

import math

from sklearn.metrics import roc_auc_score

from generator.attacks import ATTACK_COUNTS
from generator.surprises import SURPRISE_PERCENT

FALSE_ALARM_LIMIT = 1  # percent of all harmless logins: normal logins and surprises together


def check_scores(scores, login_ids):
    """Return {login_id: score} with the IDs as text and the scores as floats, or raise a ValueError."""
    checked = {}
    for login_id, score in scores.items():
        try:
            number = float(score)
        except (TypeError, ValueError):
            number = math.nan
        if not math.isfinite(number):
            raise ValueError(f"the score of login {login_id} is missing or infinite: {score}")
        if str(login_id) in checked:
            raise ValueError(f"login {login_id} has more than one score")
        checked[str(login_id)] = number
    expected = {str(login_id) for login_id in login_ids}
    without_score = len(expected - checked.keys())
    unknown = len(checked.keys() - expected)
    if without_score or unknown:
        raise ValueError(
            f"the scores and the labels don't match: {without_score} logins have no score, "
            f"and {unknown} scores belong to unknown logins"
        )
    return checked


def choose_threshold(harmless_scores):
    """Return the threshold that flags as many logins as possible, but never more than the limit.

    With 1021 harmless logins, 10 may be flagged, so the threshold is the 11th highest score.
    Logins with exactly this score are not flagged, so equal scores can't pass the limit.
    """
    allowed = len(harmless_scores) * FALSE_ALARM_LIMIT // 100
    return sorted(harmless_scores, reverse=True)[allowed]


def count_flagged(login_ids, scores, threshold):
    flagged = sum(scores[str(login_id)] > threshold for login_id in login_ids)
    percent = round(100 * flagged / len(login_ids), 2) if login_ids else None
    return {"flagged": flagged, "total": len(login_ids), "percent": percent}


def measure(groups, scores, threshold):
    """Return all the results. The groups are {group name: login IDs}, from group_logins."""
    counts = {name: count_flagged(login_ids, scores, threshold) for name, login_ids in groups.items()}
    attacks, harmless = ([scores[str(i)] for i in groups[name]] for name in ("All attacks", "All harmless"))
    auc = roc_auc_score([1] * len(attacks) + [0] * len(harmless), attacks + harmless)
    return {
        "false_alarm_limit_percent": FALSE_ALARM_LIMIT,
        "threshold": threshold,
        "roc_auc": round(float(auc), 4),
        "attacks_caught": counts["All attacks"],
        "false_alarms": counts["All harmless"],
        "attacks_caught_by_type": {name: counts[name] for name in ATTACK_COUNTS},
        "false_alarms_by_type": {name: counts[name] for name in ["normal", *SURPRISE_PERCENT]},
    }
