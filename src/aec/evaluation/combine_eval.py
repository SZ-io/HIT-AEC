"""Fits 0-1 calibration, compares combination strategies, and tunes 4-level decision thresholds.

Uses ONLY harmless validation logins for calibration and validation ONLY for comparisons.
Never opens the test split.

From src/aec: python -m evaluation.combine_eval
"""

import math
from collections import Counter

from evaluation.evaluate import RESULTS_FOLDER, evaluate
from features.login_features import FeatureCalculator, calculate_features
from generator.data_check import COMBINED_RULE, check_history, print_table
from generator.dataset import load_part
from models.calibration import CALIBRATION_FILE, fit_calibrator
from models.training import quiet_evaluate
from service.decision import (
    DECISIONS,
    MODEL_FAMILIES,
    SAFETY_THRESHOLD,
    THRESHOLDS_FILE,
    classify,
    combine_scores,
    save_thresholds,
)


def available_models():
    """Load all trained models currently saved in models/saved."""
    import importlib

    specs = [
        ("models.isolation_forest", "IsolationForestModel"),
        ("models.local_outlier_factor", "LocalOutlierFactorModel"),
        ("models.gaussian_mixture", "GaussianMixtureModel"),
        ("models.autoencoder", "AutoencoderModel"),
        ("models.variational_autoencoder", "VariationalAutoencoderModel"),
        ("models.compression", "CompressionModel"),
    ]
    loaded = []
    for module_name, class_name in specs:
        try:
            module = importlib.import_module(module_name)
            model_class = getattr(module, class_name)
            loaded.append(model_class.load())
        except (ImportError, FileNotFoundError):
            continue
    return loaded


def validation_data():
    """Load train (history only) and validation (logins + labels). Never opens test."""
    train_logins = load_part("train", with_labels=False)
    val_pairs = load_part("validation", with_labels=True)
    calculator = FeatureCalculator()
    calculate_features(train_logins, calculator)
    val_logins = [login for login, _ in val_pairs]
    val_features = calculate_features(val_logins, calculator)
    return train_logins, val_pairs, val_logins, val_features


def raw_scores_for_model(model, val_logins, val_features):
    if getattr(model, "uses_raw_logins", False):
        return model.score(val_logins)
    return model.score(val_features)


def percentile(sorted_values, q):
    """Nearest-rank-interpolated percentile in [0, 1]."""
    n = len(sorted_values)
    idx = q * (n - 1)
    lo = int(math.floor(idx))
    hi = min(lo + 1, n - 1)
    frac = idx - lo
    return sorted_values[lo] + frac * (sorted_values[hi] - sorted_values[lo])


def tune_thresholds(harmless_combined):
    """Choose allow/monitor/verify/block thresholds strictly from harmless validation scores.

    Targets low user friction:
    - monitor: ~95th percentile (~5% silently monitored, no user interruption)
    - extra_verification: ~98.8th percentile (~1.2% asked to verify)
    - block: ~99.6th percentile (~0.4% blocked)
    """
    ordered = sorted(harmless_combined)
    monitor = round(percentile(ordered, 0.95), 4)
    verify = round(percentile(ordered, 0.988), 4)
    block = round(percentile(ordered, 0.996), 4)
    # Keep strictly increasing inside (0, 1).
    monitor = max(0.05, min(monitor, 0.90))
    verify = max(round(monitor + 0.01, 4), min(verify, 0.95))
    block = max(round(verify + 0.01, 4), min(block, 0.995))
    return {"monitor": monitor, "extra_verification": verify, "block": block}


def main():
    models = available_models()
    if not models:
        raise SystemExit("No saved models found in models/saved")

    train_logins, val_pairs, val_logins, val_features = validation_data()
    ids = [str(login.login_id) for login in val_logins]
    harmless_mask = [not label.is_attack for _, label in val_pairs]
    is_attack = [label.is_attack for _, label in val_pairs]

    raw_by_model = {m.name: raw_scores_for_model(m, val_logins, val_features) for m in models}
    harmless_raw = {
        name: [s for s, ok in zip(scores, harmless_mask) if ok] for name, scores in raw_by_model.items()
    }

    calibrator = fit_calibrator(harmless_raw)
    calibrator.save(CALIBRATION_FILE)
    print(f"Saved calibration ({len(models)} models) to {CALIBRATION_FILE}")

    norm_by_model = {
        name: [calibrator.normalize(name, s) for s in scores] for name, scores in raw_by_model.items()
    }

    # Simple rule signal (0 or 1) for the extra comparison requested in issue #23.
    alarms = check_history(train_logins + val_logins)
    rule_signal = [1.0 if alarms[login.login_id][COMBINED_RULE] else 0.0 for login in val_logins]

    strategies = {
        "combined_average": {},
        "combined_max": {},
        "combined_safety_rule": {},
        "combined_safety_with_rules": {},
    }
    safety_triggers = {"harmless": 0, "attacks": 0}
    combined_for_thresholds = []

    for i, login_id in enumerate(ids):
        row = {name: norm_by_model[name][i] for name in norm_by_model}
        avg_score = round(sum(row.values()) / len(row), 6)
        max_score = round(max(row.values()), 6)
        safe_score, _, triggered = combine_scores(row, MODEL_FAMILIES)
        row_with_rules = row | {"simple_rules": rule_signal[i]}
        safe_rules_score, _, _ = combine_scores(row_with_rules, MODEL_FAMILIES | {"simple_rules": "rules"})

        strategies["combined_average"][login_id] = avg_score
        strategies["combined_max"][login_id] = max_score
        strategies["combined_safety_rule"][login_id] = safe_score
        strategies["combined_safety_with_rules"][login_id] = safe_rules_score

        if harmless_mask[i]:
            combined_for_thresholds.append(safe_score)
            if triggered:
                safety_triggers["harmless"] += 1
        elif triggered:
            safety_triggers["attacks"] += 1

    print("\n## Combination Strategy Comparison (validation, <= 1% false alarms)\n")
    rows = []
    for name, score_map in strategies.items():
        res = quiet_evaluate(name, score_map)
        rows.append([
            name,
            f"{res['attacks_caught']['percent']:.1f}% ({res['attacks_caught']['flagged']}/75)",
            f"{res['false_alarms']['percent']:.2f}% ({res['false_alarms']['flagged']}/1021)",
            f"{res['roc_auc']:.3f}",
        ])
    print_table(["Strategy", "Attacks caught", "False alarms", "ROC AUC"], rows)
    print(
        f"Safety rule (>{SAFETY_THRESHOLD} in 2+ families) triggered on "
        f"{safety_triggers['attacks']}/75 attacks and {safety_triggers['harmless']}/1021 harmless logins.\n"
    )

    # Save official evaluation result for combined_safety_rule.
    evaluate("combined_safety_rule", strategies["combined_safety_rule"], results_folder=RESULTS_FOLDER)

    # Tune and save 4-level decision thresholds strictly on harmless validation scores.
    thresholds = tune_thresholds(combined_for_thresholds)
    save_thresholds(thresholds, THRESHOLDS_FILE)
    print(f"Saved decision thresholds to {THRESHOLDS_FILE}: {thresholds}\n")

    harmless_counts = Counter()
    attack_counts = Counter()
    for i, login_id in enumerate(ids):
        decision = classify(strategies["combined_safety_rule"][login_id], thresholds)
        if is_attack[i]:
            attack_counts[decision] += 1
        else:
            harmless_counts[decision] += 1

    print("## Four Decision Levels on Validation\n")
    total_h = sum(harmless_counts.values())
    total_a = sum(attack_counts.values())
    print_table(
        ["Decision", "Harmless logins", "Attacks"],
        [
            [
                d,
                f"{harmless_counts[d]} ({100 * harmless_counts[d] / total_h:.1f}%)",
                f"{attack_counts[d]} ({100 * attack_counts[d] / total_a:.1f}%)",
            ]
            for d in DECISIONS
        ],
    )


if __name__ == "__main__":
    main()
