"""Combines the scores of the models into one risk score and one decision.

This is a simple first version. Milestone 5 replaces it, and only this file has to change.
"""

DECISIONS = ["allow", "monitor", "extra_verification"]  # for 0, 1, and 2 or more models above their threshold


def decide(scores, thresholds):
    """Return (risk score, decision). Both arguments are {model name: number}."""
    flagged = sum(scores[name] > thresholds[name] for name in scores)
    decision = DECISIONS[min(flagged, len(DECISIONS) - 1)]
    return max(risk(scores[name], thresholds[name]) for name in scores), decision


def risk(score, threshold):
    """Turn a model's score into a number from 0 to 1. Exactly at the threshold it is 0.5.

    Our two models never give a negative score. If another model does, its risk is 0.
    """
    if threshold <= 0:
        raise ValueError(f"a threshold must be above 0, not {threshold}")
    score = max(score, 0)
    return score / (score + threshold)
