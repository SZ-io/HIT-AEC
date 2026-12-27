"""Shows how the features look on validation, for normal logins, surprises and each type of attack.

From src/aec: python -m features.feature_report
It reads train and validation, prints two tables and writes nothing. It never opens the test part.
The labels are used only here, to group the results. The features themselves never see them.
"""

from sklearn.metrics import roc_auc_score

from features.login_features import FEATURE_NAMES, FeatureCalculator, calculate_features
from generator.attacks import ATTACK_COUNTS
from generator.data_check import group_logins, print_table
from generator.dataset import load_part
from generator.surprises import SURPRISE_PERCENT

# For these features a high value is suspicious. For all the others, a low value is.
HIGH_IS_SUSPICIOUS = {"failed_now", "failed_24h", "failed_7d", "travel_speed_kmh"}
USEFUL_SCORE = 0.7  # only for the summary line. 0.5 is guessing and 1 is perfect.


def validation_features():
    """Return the validation pairs and {login_id: features}. The history starts from train."""
    calculator = FeatureCalculator()
    calculate_features(load_part("train", with_labels=False), calculator)
    pairs = load_part("validation", with_labels=True)
    logins = [login for login, _ in pairs]
    features = calculate_features(logins, calculator)
    return pairs, {login.login_id: row for login, row in zip(logins, features)}


def report_groups(pairs):
    """Return {group name: login IDs} for normal logins, all surprises together and each attack type."""
    groups = group_logins(pairs)
    surprises = [login_id for name in SURPRISE_PERCENT for login_id in groups[name]]
    return {"normal": groups["normal"], "surprises": surprises} | {name: groups[name] for name in ATTACK_COUNTS}


def average(name, login_ids, features):
    return sum(getattr(features[login_id], name) for login_id in login_ids) / len(login_ids)


def separation(name, attack_ids, harmless_ids, features):
    """How well this feature alone separates the attacks from the harmless logins (ROC AUC)."""
    sign = 1 if name in HIGH_IS_SUSPICIOUS else -1
    scores = [sign * getattr(features[login_id], name) for login_id in attack_ids + harmless_ids]
    return roc_auc_score([1] * len(attack_ids) + [0] * len(harmless_ids), scores)


def main():
    pairs, features = validation_features()
    groups = report_groups(pairs)
    harmless = groups["normal"] + groups["surprises"]

    print("# Feature report: validation\n")
    print("## Average of each feature\n")
    rows = [
        [name] + [f"{average(name, login_ids, features):.2f}" for login_ids in groups.values()]
        for name in FEATURE_NAMES
    ]
    print_table(["Feature"] + [f"{name} ({len(login_ids)})" for name, login_ids in groups.items()], rows)
    print("What it shows: a feature can help with an attack type if its average is far from the normal one.\n")

    print("## How well each feature alone finds each attack type\n")
    scores = {
        name: {attack: separation(name, groups[attack], harmless, features) for attack in ATTACK_COUNTS}
        for name in FEATURE_NAMES
    }
    rows = [[name] + [f"{score:.2f}" for score in scores[name].values()] for name in FEATURE_NAMES]
    print_table(["Feature", *ATTACK_COUNTS], rows)
    print("What it shows: 1 is perfect, 0.5 is guessing, and below 0.5 the attacks look more ordinary than real users.\n")

    print(f"## Features with {USEFUL_SCORE} or more, best first\n")
    rows = []
    for attack in ATTACK_COUNTS:
        useful = [name for name in FEATURE_NAMES if scores[name][attack] >= USEFUL_SCORE]
        useful.sort(key=lambda name: -scores[name][attack])
        rows.append([attack, ", ".join(useful) or "none"])
    print_table(["Attack type", "Features"], rows)
    print("What it shows: where to look first. Each type has few attacks here, so small differences mean little.")


if __name__ == "__main__":
    main()
