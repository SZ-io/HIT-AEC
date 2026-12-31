"""Runs the one-time frozen final evaluation on the untouched test split across 5 seeds.

Seed 42 loads the frozen models, calibrator, and decision thresholds committed in models/saved/.
Seeds 43-46 retrain all 6 models on harmless train logins only using the exact frozen hyperparameters,
calibrate strictly on harmless validation logins, and tune decision thresholds strictly on validation.
Nothing is ever tuned on test.

From src/aec: python -m evaluation.final_test
"""

import contextlib
import io
import json
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluation.combine_eval import available_models, raw_scores_for_model, tune_thresholds
from evaluation.evaluate import evaluate
from features.login_features import FeatureCalculator, calculate_features
from generator.attacks import ATTACK_COUNTS
from generator.data_check import COMBINED_RULE, check_history, print_table
from generator.dataset import dataset_folder, load_part, save_dataset, write_text
from generator.surprises import SURPRISE_PERCENT
from models.autoencoder import AutoencoderModel
from models.calibration import CALIBRATION_FILE, ScoreCalibrator, fit_calibrator
from models.charts import GRID, TEXT
from models.compression import CompressionModel
from models.gaussian_mixture import GaussianMixtureModel
from models.isolation_forest import IsolationForestModel
from models.local_outlier_factor import LocalOutlierFactorModel
from models.variational_autoencoder import VariationalAutoencoderModel
from service.decision import (
    DECISIONS,
    MODEL_FAMILIES,
    SAFETY_THRESHOLD,
    THRESHOLDS_FILE,
    classify,
    combine_scores,
    load_thresholds,
)

SEEDS = [42, 43, 44, 45, 46]
FROZEN_SEED = 42
WEEKS = 24
WORKERS = 4  # seeds 43..46 train in parallel; seed 42 loads frozen models
FINAL_TEST_DIR = Path(__file__).parent / "final_test"
CHARTS_DIR = Path(__file__).parent.parent / "docs" / "charts"
BASELINE_DIR = Path(__file__).parent.parent / "baseline"

MODEL_ORDER = [
    "isolation_forest",
    "local_outlier_factor",
    "gaussian_mixture",
    "autoencoder",
    "variational_autoencoder",
    "compression",
]
CLASSICAL_MODELS = ["isolation_forest", "local_outlier_factor", "gaussian_mixture"]
CLASSICAL_NEURAL_MODELS = [*CLASSICAL_MODELS, "autoencoder", "variational_autoencoder"]
METHOD_ORDER = [
    "at_least_two_rules",
    *MODEL_ORDER,
    "classical_only",
    "classical_plus_neural",
    "combined_average",
    "combined_safety_rule",
]
DISPLAY_NAMES = {
    "at_least_two_rules": "At least two rules",
    "isolation_forest": "Isolation Forest",
    "local_outlier_factor": "Local Outlier Factor",
    "gaussian_mixture": "Gaussian Mixture",
    "autoencoder": "Autoencoder",
    "variational_autoencoder": "Variational AE",
    "compression": "Compression (zlib)",
    "classical_only": "Classical family avg",
    "classical_plus_neural": "Classical + Neural avg",
    "combined_average": "Combined (avg, 6 models)",
    "combined_safety_rule": "Combined (safety rule)",
}
HARMLESS_TYPES = ["normal", *SURPRISE_PERCENT]
ATTACK_TYPES = list(ATTACK_COUNTS)


def ensure_dataset(seed, weeks=WEEKS):
    folder = dataset_folder(seed, weeks)
    if not (folder / "info.json").exists():
        save_dataset(seed, weeks, folder=folder)
    return folder


def prepare_seed_data(seed, weeks=WEEKS):
    """Load train, validation, and test in time order, building causal features without label leakage."""
    folder = ensure_dataset(seed, weeks)
    train_pairs = load_part("train", with_labels=True, folder=folder)
    val_pairs = load_part("validation", with_labels=True, folder=folder)
    test_pairs = load_part("test", with_labels=True, folder=folder)

    calculator = FeatureCalculator()
    harmless_train_features = []
    harmless_train_logins = []
    for login, label in train_pairs:
        row = calculator.process(login)
        if not label.is_attack:
            harmless_train_features.append(row)
            harmless_train_logins.append(login)

    val_logins = [login for login, _ in val_pairs]
    val_features = calculate_features(val_logins, calculator)
    test_logins = [login for login, _ in test_pairs]
    test_features = calculate_features(test_logins, calculator)

    all_logins = [login for login, _ in train_pairs] + val_logins + test_logins
    alarms = check_history(all_logins)

    return {
        "harmless_train_features": harmless_train_features,
        "harmless_train_logins": harmless_train_logins,
        "val_pairs": val_pairs,
        "val_logins": val_logins,
        "val_features": val_features,
        "test_pairs": test_pairs,
        "test_logins": test_logins,
        "test_features": test_features,
        "alarms": alarms,
    }


def train_models_for_seed(data, seed):
    """Train all 6 models on harmless train logins only using exact frozen hyperparameters."""
    features = data["harmless_train_features"]
    logins = data["harmless_train_logins"]
    return [
        IsolationForestModel(seed=seed).train(features),
        LocalOutlierFactorModel(seed=seed).train(features),
        GaussianMixtureModel(seed=seed).train(features),
        AutoencoderModel(seed=seed).train(features),
        VariationalAutoencoderModel(seed=seed).train(features),
        CompressionModel(seed=seed).train(logins),
    ]


def _score_split(models, calibrator, logins, features, alarms):
    ids = [str(login.login_id) for login in logins]
    raw_by_model = {model.name: raw_scores_for_model(model, logins, features) for model in models}
    norm_by_model = {
        name: [calibrator.normalize(name, score) for score in scores] for name, scores in raw_by_model.items()
    }
    score_maps = {name: dict(zip(ids, scores)) for name, scores in raw_by_model.items()}
    score_maps["at_least_two_rules"] = {
        str(login.login_id): int(alarms[login.login_id][COMBINED_RULE]) for login in logins
    }
    score_maps["classical_only"] = {}
    score_maps["classical_plus_neural"] = {}
    score_maps["combined_average"] = {}
    score_maps["combined_safety_rule"] = {}
    triggered_flags = []

    for i, login_id in enumerate(ids):
        row = {name: norm_by_model[name][i] for name in MODEL_ORDER if name in norm_by_model}
        score_maps["classical_only"][login_id] = round(
            sum(row[name] for name in CLASSICAL_MODELS) / len(CLASSICAL_MODELS), 6
        )
        score_maps["classical_plus_neural"][login_id] = round(
            sum(row[name] for name in CLASSICAL_NEURAL_MODELS) / len(CLASSICAL_NEURAL_MODELS), 6
        )
        safe_score, mean_score, triggered = combine_scores(row, MODEL_FAMILIES, SAFETY_THRESHOLD)
        score_maps["combined_average"][login_id] = mean_score
        score_maps["combined_safety_rule"][login_id] = safe_score
        triggered_flags.append(triggered)

    return raw_by_model, score_maps, triggered_flags


def _decision_breakdown(pairs, combined_scores, triggered_flags, thresholds):
    overall_h = Counter()
    overall_a = Counter()
    by_harmless = {kind: Counter() for kind in HARMLESS_TYPES}
    by_attack = {kind: Counter() for kind in ATTACK_TYPES}
    safety_h = 0
    safety_a = 0
    total_h = 0
    total_a = 0

    for (login, label), triggered in zip(pairs, triggered_flags):
        decision = classify(combined_scores[str(login.login_id)], thresholds)
        if label.is_attack:
            total_a += 1
            overall_a[decision] += 1
            by_attack[label.attack_type][decision] += 1
            if triggered:
                safety_a += 1
        else:
            total_h += 1
            overall_h[decision] += 1
            kind = "normal" if label.scenario == "regular_trip" else label.scenario
            by_harmless[kind][decision] += 1
            if triggered:
                safety_h += 1

    return {
        "thresholds": thresholds,
        "safety_threshold": SAFETY_THRESHOLD,
        "safety_rule_triggers": {
            "harmless": safety_h,
            "harmless_total": total_h,
            "attacks": safety_a,
            "attacks_total": total_a,
        },
        "by_decision_overall": {
            "harmless": {d: overall_h[d] for d in DECISIONS},
            "attacks": {d: overall_a[d] for d in DECISIONS},
        },
        "by_harmless_type": {kind: {d: by_harmless[kind][d] for d in DECISIONS} for kind in HARMLESS_TYPES},
        "by_attack_type": {kind: {d: by_attack[kind][d] for d in DECISIONS} for kind in ATTACK_TYPES},
    }


def run_seed(seed, out_root=FINAL_TEST_DIR, weeks=WEEKS):
    """Run full frozen validation -> test evaluation for one seed and save results."""
    seed_dir = Path(out_root) / f"seed_{seed}"
    seed_dir.mkdir(parents=True, exist_ok=True)
    data_folder = ensure_dataset(seed, weeks)
    data = prepare_seed_data(seed, weeks)

    if seed == FROZEN_SEED:
        models = available_models()
        model_names = {m.name for m in models}
        if not set(MODEL_ORDER).issubset(model_names):
            missing = sorted(set(MODEL_ORDER) - model_names)
            raise RuntimeError(f"Missing frozen saved models: {missing}")
        calibrator = ScoreCalibrator.load(CALIBRATION_FILE)
        thresholds = load_thresholds(THRESHOLDS_FILE)
        frozen_source = "models/saved"
    else:
        models = train_models_for_seed(data, seed)
        val_raw = {m.name: raw_scores_for_model(m, data["val_logins"], data["val_features"]) for m in models}
        harmless_val_raw = {
            name: [score for score, (_, label) in zip(scores, data["val_pairs"]) if not label.is_attack]
            for name, scores in val_raw.items()
        }
        calibrator = fit_calibrator(harmless_val_raw)
        thresholds = None
        frozen_source = f"retrained_seed_{seed}"

    _, val_maps, val_triggers = _score_split(
        models, calibrator, data["val_logins"], data["val_features"], data["alarms"]
    )
    if thresholds is None:
        harmless_combined = [
            val_maps["combined_safety_rule"][str(login.login_id)]
            for login, label in data["val_pairs"]
            if not label.is_attack
        ]
        thresholds = tune_thresholds(harmless_combined)

    _, test_maps, test_triggers = _score_split(
        models, calibrator, data["test_logins"], data["test_features"], data["alarms"]
    )

    val_results = {}
    test_results = {}
    with contextlib.redirect_stdout(io.StringIO()):
        for name in METHOD_ORDER:
            val_results[name] = evaluate(
                name, val_maps[name], final_test=False, data_folder=data_folder, results_folder=seed_dir
            )
            test_results[name] = evaluate(
                name, test_maps[name], final_test=True, data_folder=data_folder, results_folder=seed_dir
            )

    levels_test = _decision_breakdown(data["test_pairs"], test_maps["combined_safety_rule"], test_triggers, thresholds)
    levels_test["seed"] = seed
    levels_test["source"] = frozen_source
    write_text(seed_dir / "decision_levels_test.json", json.dumps(levels_test, indent=2) + "\n")

    val_safety = {
        "harmless": sum(1 for (_, lbl), t in zip(data["val_pairs"], val_triggers) if not lbl.is_attack and t),
        "attacks": sum(1 for (_, lbl), t in zip(data["val_pairs"], val_triggers) if lbl.is_attack and t),
    }
    return {
        "seed": seed,
        "source": frozen_source,
        "thresholds": thresholds,
        "validation_safety_triggers": val_safety,
        "test_safety_triggers": levels_test["safety_rule_triggers"],
        "validation": val_results,
        "test": test_results,
        "decision_levels_test": levels_test,
    }


def _stat_block(values):
    mean = sum(values) / len(values)
    return {
        "mean": round(mean, 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "values": [round(v, 4) for v in values],
    }


def aggregate_runs(seed_outputs):
    methods = {}
    for name in METHOD_ORDER:
        test_list = [run["test"][name] for run in seed_outputs]
        val_list = [run["validation"][name] for run in seed_outputs]
        by_attack = {}
        for attack in ATTACK_TYPES:
            flagged = [r["attacks_caught_by_type"][attack]["flagged"] for r in test_list]
            percents = [r["attacks_caught_by_type"][attack]["percent"] for r in test_list]
            total = test_list[0]["attacks_caught_by_type"][attack]["total"]
            by_attack[attack] = {
                "total": total,
                "flagged": _stat_block(flagged),
                "percent": _stat_block(percents),
            }
        by_harmless = {}
        for kind in HARMLESS_TYPES:
            flagged = [r["false_alarms_by_type"][kind]["flagged"] for r in test_list]
            percents = [r["false_alarms_by_type"][kind]["percent"] for r in test_list]
            total = test_list[0]["false_alarms_by_type"][kind]["total"]
            by_harmless[kind] = {
                "total": total,
                "flagged": _stat_block(flagged),
                "percent": _stat_block(percents),
            }
        methods[name] = {
            "display_name": DISPLAY_NAMES[name],
            "test_attacks_caught_total": test_list[0]["attacks_caught"]["total"],
            "test_harmless_total": test_list[0]["false_alarms"]["total"],
            "attacks_caught_percent": _stat_block([r["attacks_caught"]["percent"] for r in test_list]),
            "attacks_caught_flagged": _stat_block([r["attacks_caught"]["flagged"] for r in test_list]),
            "false_alarms_percent": _stat_block([r["false_alarms"]["percent"] for r in test_list]),
            "false_alarms_flagged": _stat_block([r["false_alarms"]["flagged"] for r in test_list]),
            "roc_auc": _stat_block([r["roc_auc"] for r in test_list]),
            "validation_attacks_caught_percent": _stat_block([r["attacks_caught"]["percent"] for r in val_list]),
            "validation_roc_auc": _stat_block([r["roc_auc"] for r in val_list]),
            "attacks_caught_by_type": by_attack,
            "false_alarms_by_type": by_harmless,
        }
    return methods


def load_baseline():
    results_path = BASELINE_DIR / "results.json"
    stability_path = BASELINE_DIR / "stability_results.json"
    baseline = {}
    if results_path.exists():
        baseline["single_run"] = json.loads(results_path.read_text(encoding="utf-8"))
    if stability_path.exists():
        stab = json.loads(stability_path.read_text(encoding="utf-8"))
        baseline["stability_summary"] = stab.get("summary", {})
    return baseline


def plot_test_by_attack_type(summary, out_path):
    """Create grouped bar chart of 5-seed mean test recall (%) per attack type with min-max error bars."""
    chart_methods = [
        ("at_least_two_rules", "Rules (2+)", "#00b894"),
        ("isolation_forest", "Isolation Forest", "#257de0"),
        ("gaussian_mixture", "Gaussian Mixture", "#d63031"),
        ("autoencoder", "Autoencoder", "#f47230"),
        ("variational_autoencoder", "Variational AE", "#e17055"),
        ("combined_average", "Combined (avg)", "#6c5ce7"),
        ("combined_safety_rule", "Combined (safety)", "#0984e3"),
    ]
    n_attacks = len(ATTACK_TYPES)
    n_methods = len(chart_methods)
    width = 0.115

    fig, ax = plt.subplots(figsize=(12, 5.2), layout="constrained")
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_title(
        "Final Test Evaluation: Attacks Caught by Type (5-Seed Mean, Min–Max Bars, Validation ≤1% FAR)",
        loc="left",
        fontsize=12,
        fontweight="bold",
        color="#1f2937",
    )

    for idx, (key, label, color) in enumerate(chart_methods):
        block = summary["methods"][key]["attacks_caught_by_type"]
        means = [block[at]["percent"]["mean"] for at in ATTACK_TYPES]
        err_lo = [max(0.0, block[at]["percent"]["mean"] - block[at]["percent"]["min"]) for at in ATTACK_TYPES]
        err_hi = [max(0.0, block[at]["percent"]["max"] - block[at]["percent"]["mean"]) for at in ATTACK_TYPES]
        positions = [x + (idx - (n_methods - 1) / 2) * width for x in range(n_attacks)]
        bars = ax.bar(
            positions,
            means,
            width=width * 0.92,
            color=color,
            label=label,
            yerr=[err_lo, err_hi],
            capsize=2,
            error_kw={"elinewidth": 0.9, "ecolor": "#374151"},
            zorder=3,
        )
        for bar, mean, hi in zip(bars, means, err_hi):
            if mean >= 8:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + hi + 1.4,
                    f"{mean:.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=6.5,
                    color="#374151",
                )

    nice_labels = [at.replace("_", "\n") for at in ATTACK_TYPES]
    ax.set_xticks(range(n_attacks), nice_labels, fontsize=10, color="#1f2937")
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_ylabel("Attacks caught (%)", color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=TEXT)
    ax.grid(axis="y", color=GRID, zorder=0)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncols=4, fontsize=8.5)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def print_summary_tables(summary):
    print("\n## Final Test Results (5 Seeds, Thresholds Frozen from Validation)\n")
    rows = []
    for name in METHOD_ORDER:
        m = summary["methods"][name]
        rows.append([
            m["display_name"],
            f"{m['attacks_caught_percent']['mean']:.1f}% ({m['attacks_caught_percent']['min']:.1f}-{m['attacks_caught_percent']['max']:.1f})",
            f"{m['false_alarms_percent']['mean']:.2f}% ({m['false_alarms_percent']['min']:.2f}-{m['false_alarms_percent']['max']:.2f})",
            f"{m['roc_auc']['mean']:.3f}",
            f"{m['validation_attacks_caught_percent']['mean']:.1f}%",
        ])
    print_table(["Method", "Test Caught (min-max)", "Test FAR (min-max)", "Test AUC", "Val Caught"], rows)

    print("\n## Final Test Recall by Attack Type (5-Seed Mean %, 40 of each per seed)\n")
    type_rows = []
    for name in METHOD_ORDER:
        m = summary["methods"][name]
        type_rows.append([
            m["display_name"],
            *[f"{m['attacks_caught_by_type'][at]['percent']['mean']:.1f}%" for at in ATTACK_TYPES],
        ])
    print_table(["Method", *ATTACK_TYPES], type_rows)

    print("\n## Safety Rule Triggers (Test Split, >0.99 in 2+ Families)\n")
    for row in summary["per_seed_safety_triggers"]:
        t = row["test"]
        print(
            f"seed {row['seed']}: {t['attacks']}/{t['attacks_total']} attacks, "
            f"{t['harmless']}/{t['harmless_total']} harmless"
        )


def main():
    FINAL_TEST_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    # Ensure all datasets exist before parallel execution.
    for seed in SEEDS:
        ensure_dataset(seed, WEEKS)

    print(f"Running frozen seed {FROZEN_SEED} (loading models/saved)...")
    frozen_out = run_seed(FROZEN_SEED, FINAL_TEST_DIR, WEEKS)

    other_seeds = [s for s in SEEDS if s != FROZEN_SEED]
    print(f"Training and evaluating seeds {other_seeds} in parallel ({WORKERS} workers)...")
    with ProcessPoolExecutor(WORKERS) as pool:
        other_outs = list(pool.map(run_seed, other_seeds))

    seed_outputs = sorted([frozen_out, *other_outs], key=lambda item: item["seed"])
    summary = {
        "seeds": SEEDS,
        "frozen_seed": FROZEN_SEED,
        "weeks": WEEKS,
        "safety_threshold": SAFETY_THRESHOLD,
        "baseline_lab2": load_baseline(),
        "methods": aggregate_runs(seed_outputs),
        "per_seed_thresholds": {str(r["seed"]): r["thresholds"] for r in seed_outputs},
        "per_seed_safety_triggers": [
            {
                "seed": r["seed"],
                "validation": r["validation_safety_triggers"],
                "test": r["test_safety_triggers"],
            }
            for r in seed_outputs
        ],
    }

    summary_path = FINAL_TEST_DIR / "summary.json"
    write_text(summary_path, json.dumps(summary, indent=2) + "\n")
    chart_path = CHARTS_DIR / "test_by_attack_type.png"
    plot_test_by_attack_type(summary, chart_path)

    print_summary_tables(summary)
    print(f"\nSaved summary: {summary_path}")
    print(f"Saved chart:   {chart_path}")
    if math.isnan(summary["methods"]["combined_safety_rule"]["roc_auc"]["mean"]):
        raise SystemExit("Invalid NaN AUC in summary")


if __name__ == "__main__":
    main()
