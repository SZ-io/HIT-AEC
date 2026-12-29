"""Compares all 6 models, the simple rules, and the combined safety rule on validation (<= 1% FAR).

Highlights attacks caught uniquely by a single model and measures Compression inference speed.
Never opens the test split.

From src/aec: python -m evaluation.compare_models
"""

import json
import time
from collections import Counter

from evaluation.combine_eval import available_models, raw_scores_for_model, validation_data
from evaluation.evaluate import RESULTS_FOLDER
from generator.attacks import ATTACK_COUNTS
from generator.data_check import print_table
from generator.dataset import write_text
from models.calibration import CALIBRATION_FILE, ScoreCalibrator
from models.compression import CompressionModel
from service.decision import MODEL_FAMILIES, combine_scores

DISPLAY_NAMES = {
    "isolation_forest": "Isolation Forest",
    "local_outlier_factor": "Local Outlier Factor",
    "gaussian_mixture": "Gaussian Mixture",
    "autoencoder": "Autoencoder",
    "variational_autoencoder": "Variational AE",
    "compression": "Compression",
}


def main():
    models = available_models()
    _, val_pairs, val_logins, val_features = validation_data()
    calibrator = ScoreCalibrator.load(CALIBRATION_FILE)

    # Measure raw scores and per-login inference speed for CompressionModel.
    raw_by_model = {}
    compression_ms = None
    for model in models:
        start = time.perf_counter()
        raw_by_model[model.name] = raw_scores_for_model(model, val_logins, val_features)
        elapsed_ms = (time.perf_counter() - start) * 1000.0 / len(val_logins)
        if isinstance(model, CompressionModel):
            compression_ms = round(elapsed_ms, 4)

    # Per-model saved validation results (threshold chosen at <= 1% FAR).
    results = {}
    flagged_by_model = {}
    for model in models:
        path = RESULTS_FOLDER / f"{model.name}_validation.json"
        res = json.loads(path.read_text(encoding="utf-8"))
        results[model.name] = res
        threshold = res["threshold"]
        flagged_by_model[model.name] = {
            i for i, score in enumerate(raw_by_model[model.name]) if score > threshold
        }

    # Add simple rules and combined safety rule.
    rules_res = json.loads((RESULTS_FOLDER / "at_least_two_rules_validation.json").read_text(encoding="utf-8"))
    combo_res = json.loads((RESULTS_FOLDER / "combined_safety_rule_validation.json").read_text(encoding="utf-8"))

    # Build main comparison table: model x attack type at <= 1% FAR on validation.
    attack_types = list(ATTACK_COUNTS)
    headers = ["Model", "Total", "FAR", "AUC", *attack_types]
    table_rows = []
    for key, label in [
        *[(m.name, DISPLAY_NAMES.get(m.name, m.name)) for m in models],
        ("at_least_two_rules", "At least two rules"),
        ("combined_safety_rule", "Combined (safety rule)"),
    ]:
        res = (
            rules_res if key == "at_least_two_rules"
            else combo_res if key == "combined_safety_rule"
            else results[key]
        )
        total = f"{res['attacks_caught']['percent']:.1f}% ({res['attacks_caught']['flagged']}/75)"
        far = f"{res['false_alarms']['percent']:.2f}%"
        auc = f"{res['roc_auc']:.3f}"
        per_type = [
            f"{res['attacks_caught_by_type'][at]['flagged']}/{res['attacks_caught_by_type'][at]['total']}"
            for at in attack_types
        ]
        table_rows.append([label, total, far, auc, *per_type])

    print("\n## Model Comparison on Validation (<= 1% false alarm rate)\n")
    print_table(headers, table_rows)

    # Identify attacks caught uniquely by ONLY one of the 6 models.
    unique_counts = Counter()
    unique_detail = []
    for i, (login, label) in enumerate(val_pairs):
        if not label.is_attack:
            continue
        catchers = [m.name for m in models if i in flagged_by_model[m.name]]
        if len(catchers) == 1:
            sole = catchers[0]
            unique_counts[(sole, label.attack_type)] += 1
            unique_detail.append({"login_id": str(login.login_id), "model": sole, "attack_type": label.attack_type})

    print("\n## Attacks Caught Uniquely by Only One Model\n")
    if unique_counts:
        print_table(
            ["Model", "Attack type", "Unique catches"],
            [[DISPLAY_NAMES.get(m, m), at, count] for (m, at), count in sorted(unique_counts.items())],
        )
    else:
        print("No attacks were caught by only a single model.")

    # Quick summary of how many total distinct attacks are caught by the union of all 6 models.
    attack_indices = {i for i, (_, label) in enumerate(val_pairs) if label.is_attack}
    union_caught = set().union(*(flagged_by_model[m.name] & attack_indices for m in models))
    print(f"\nUnion of all {len(models)} models catches {len(union_caught)}/{len(attack_indices)} attacks.")
    if compression_ms is not None:
        print(f"Compression inference speed: {compression_ms:.4f} ms / login (CPU, zlib).")

    # Also compute live combined safety rule trigger rate on validation.
    norm_rows = {
        m.name: [calibrator.normalize(m.name, s) for s in raw_by_model[m.name]] for m in models
    }
    triggered_attacks = 0
    for i in attack_indices:
        _, _, trig = combine_scores({name: norm_rows[name][i] for name in norm_rows}, MODEL_FAMILIES)
        if trig:
            triggered_attacks += 1
    print(f"Safety rule triggered on {triggered_attacks}/{len(attack_indices)} validation attacks.")

    summary = {
        "part": "validation",
        "models": [m.name for m in models],
        "compression_ms_per_login": compression_ms,
        "union_attacks_caught": len(union_caught),
        "total_attacks": len(attack_indices),
        "unique_catches": unique_detail,
        "results": {**results, "at_least_two_rules": rules_res, "combined_safety_rule": combo_res},
    }
    out_path = RESULTS_FOLDER / "model_comparison_validation.json"
    write_text(out_path, json.dumps(summary, indent=2) + "\n")
    print(f"\nSaved comparison summary to {out_path}")


if __name__ == "__main__":
    main()
