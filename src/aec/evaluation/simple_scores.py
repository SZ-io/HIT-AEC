"""Evaluates four simple scores on validation. These are the numbers our models must beat.

From src/aec: python -m evaluation.simple_scores
It reads train and validation, and never opens the test part.
"""

import random

from evaluation.evaluate import evaluate
from features.feature_report import validation_features
from features.login_features import MAX_IP_USES
from generator.data_check import (
    COMBINED_RULE,
    MANY_FAILED_ATTEMPTS,
    SIMPLE_RULES,
    alarm_percent,
    check_history,
    group_logins,
)
from generator.dataset import load_part

NEW_IP_RULE = SIMPLE_RULES[0]
SEED = 42


def random_scores(login_ids):
    numbers = random.Random(SEED)
    return {login_id: numbers.random() for login_id in login_ids}


def rule_scores(rule, login_ids, alarms):
    """1 if the rule raises an alarm, and 0 if not."""
    return {login_id: int(alarms[login_id][rule]) for login_id in login_ids}


def failed_and_ip_score(features):
    """From 0 to 2. Failed attempts and a rarely used IP address count equally.

    Fixed before looking at the results. Don't tune it.
    """
    failed = min(features.failed_now, MANY_FAILED_ATTEMPTS) / MANY_FAILED_ATTEMPTS
    unfamiliar_ip = (MAX_IP_USES - features.ip_uses) / MAX_IP_USES
    return failed + unfamiliar_ip


def print_rule_without_limit(rule, groups, alarms):
    """A rule only says yes or no, so it can't be made stricter to stay under the limit."""
    caught, false_alarms = (alarm_percent(rule, groups[name], alarms) for name in ("All attacks", "All harmless"))
    print(f"Without our limit, this rule catches {caught:.1f}% of attacks, with {false_alarms:.1f}% false alarms.\n")


def main():
    try:
        pairs, features = validation_features()
        logins = load_part("train", with_labels=False) + [login for login, _ in pairs]
    except FileNotFoundError as error:
        raise SystemExit(str(error))  # only the message, without the long Python error
    alarms = check_history(logins)

    evaluate("random", random_scores(features))
    evaluate("new_ip", rule_scores(NEW_IP_RULE, features, alarms))
    print_rule_without_limit(NEW_IP_RULE, group_logins(pairs), alarms)
    evaluate("at_least_two_rules", rule_scores(COMBINED_RULE, features, alarms))
    evaluate("failed_and_ip", {login_id: failed_and_ip_score(row) for login_id, row in features.items()})


if __name__ == "__main__":
    main()
