"""Leave-one-attack-out unseen attack evaluation on the frozen seed=42 models.

For each attack type A:
1. On validation, ignore attack type A and pick the single best model by attacks caught
   on the remaining 4 attack types (<= 1% false alarms).
2. On test, measure how well that chosen single model, the 6-model average, the safety rule,
   and the simple rule baseline catch the held-out attack type A (40 attacks).

Because models are trained strictly on harmless logins, attack type A is never used for training
OR for model selection.

From src/aec: python -m evaluation.unseen_attacks
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluation.combine_eval import available_models, raw_scores_for_model
from evaluation.final_test import (
    ATTACK_TYPES,
    CHARTS_DIR,
    DISPLAY_NAMES,
    FINAL_TEST_DIR,
    FROZEN_SEED,
    MODEL_ORDER,
    _score_split,
    prepare_seed_data,
)
from generator.data_check import print_table
from generator.dataset import write_text
from models.calibration import CALIBRATION_FILE, ScoreCalibrator
from models.charts import GRID, TEXT
from service.decision import SAFETY_THRESHOLD

OUT_FILE = FINAL_TEST_DIR / "unseen_attacks.json"
CHART_FILE = CHARTS_DIR / "unseen_attacks.png"


def _load_validation_threshold(seed_dir, method_name):
    path = Path(seed_dir) / f"{method_name}_validation.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}. Run: python -m evaluation.final_test")
    return json.loads(path.read_text(encoding="utf-8"))["threshold"]


def evaluate_unseen(seed_dir, val_pairs, test_pairs, val_maps, test_maps):
    thresholds = {
        name: _load_validation_threshold(seed_dir, name)
        for name in [*MODEL_ORDER, "combined_average", "combined_safety_rule", "at_least_two_rules"]
    }

    def caught_on_type(pairs, score_map, threshold, attack_type):
        ids = [str(login.login_id) for login, label in pairs if label.is_attack and label.attack_type == attack_type]
        flagged = sum(score_map[login_id] > threshold for login_id in ids)
        return flagged, len(ids)

    results = []
    for held_out in ATTACK_TYPES:
        other_types = [t for t in ATTACK_TYPES if t != held_out]
        val_other_counts = {}
        for model_name in MODEL_ORDER:
            total_flagged = sum(
                caught_on_type(val_pairs, val_maps[model_name], thresholds[model_name], t)[0]
                for t in other_types
            )
            val_other_counts[model_name] = total_flagged

        best_model = max(MODEL_ORDER, key=lambda name: val_other_counts[name])

        best_flagged, total = caught_on_type(test_pairs, test_maps[best_model], thresholds[best_model], held_out)
        avg_flagged, _ = caught_on_type(test_pairs, test_maps["combined_average"], thresholds["combined_average"], held_out)
        safe_flagged, _ = caught_on_type(
            test_pairs, test_maps["combined_safety_rule"], thresholds["combined_safety_rule"], held_out
        )
        rules_flagged, _ = caught_on_type(
            test_pairs, test_maps["at_least_two_rules"], thresholds["at_least_two_rules"], held_out
        )

        results.append({
            "held_out_attack": held_out,
            "best_single_model_on_other_4_val": best_model,
            "best_single_model_display": DISPLAY_NAMES[best_model],
            "val_other_4_caught": val_other_counts[best_model],
            "test_total": total,
            "best_single_test": {"flagged": best_flagged, "percent": round(100 * best_flagged / total, 2)},
            "combined_average_test": {"flagged": avg_flagged, "percent": round(100 * avg_flagged / total, 2)},
            "combined_safety_rule_test": {"flagged": safe_flagged, "percent": round(100 * safe_flagged / total, 2)},
            "at_least_two_rules_test": {"flagged": rules_flagged, "percent": round(100 * rules_flagged / total, 2)},
        })

    return {
        "seed": FROZEN_SEED,
        "safety_threshold": SAFETY_THRESHOLD,
        "rows": results,
        "average_percent": {
            "best_single": round(sum(r["best_single_test"]["percent"] for r in results) / len(results), 2),
            "combined_average": round(sum(r["combined_average_test"]["percent"] for r in results) / len(results), 2),
            "combined_safety_rule": round(
                sum(r["combined_safety_rule_test"]["percent"] for r in results) / len(results), 2
            ),
            "at_least_two_rules": round(sum(r["at_least_two_rules_test"]["percent"] for r in results) / len(results), 2),
        },
    }


def plot_unseen(data, out_path):
    rows = data["rows"]
    attacks = [r["held_out_attack"].replace("_", "\n") for r in rows]
    series = [
        ("at_least_two_rules_test", "Rules (2+)", "#00b894"),
        ("best_single_test", "Best single model\n(chosen on other 4)", "#f47230"),
        ("combined_average_test", "Combined (avg)", "#6c5ce7"),
        ("combined_safety_rule_test", "Combined (safety)", "#0984e3"),
    ]
    n = len(rows)
    width = 0.19

    fig, ax = plt.subplots(figsize=(11.2, 4.9), layout="constrained")
    fig.patch.set_facecolor("white")
    ax.set_title(
        "Unseen Attack Test (Leave-One-Attack-Out, Frozen Seed 42, Validation ≤1% FAR)",
        loc="left",
        fontsize=11.5,
        fontweight="bold",
        color="#1f2937",
    )

    for idx, (field, label, color) in enumerate(series):
        vals = [r[field]["percent"] for r in rows]
        positions = [i + (idx - (len(series) - 1) / 2) * width for i in range(n)]
        bars = ax.bar(positions, vals, width=width * 0.92, color=color, label=label, zorder=3)
        for bar, v in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 1.5,
                f"{v:.0f}%",
                ha="center",
                va="bottom",
                fontsize=7.2,
                color="#374151",
            )

    ax.set_xticks(range(n), attacks, fontsize=9.5, color="#1f2937")
    ax.set_ylim(0, 114)
    ax.set_ylabel("Held-out attack caught (%)", color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=TEXT)
    ax.grid(axis="y", color=GRID, zorder=0)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncols=4, fontsize=8.5)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    seed_dir = FINAL_TEST_DIR / f"seed_{FROZEN_SEED}"
    if not seed_dir.exists():
        raise SystemExit(f"Missing {seed_dir}. Run: python -m evaluation.final_test")

    models = available_models()
    calibrator = ScoreCalibrator.load(CALIBRATION_FILE)
    data = prepare_seed_data(FROZEN_SEED)

    # Confirm raw scores work cleanly before scoring maps.
    _ = {m.name: raw_scores_for_model(m, data["val_logins"][:1], data["val_features"][:1]) for m in models}

    _, val_maps, _ = _score_split(models, calibrator, data["val_logins"], data["val_features"], data["alarms"])
    _, test_maps, _ = _score_split(models, calibrator, data["test_logins"], data["test_features"], data["alarms"])

    result = evaluate_unseen(seed_dir, data["val_pairs"], data["test_pairs"], val_maps, test_maps)
    write_text(OUT_FILE, json.dumps(result, indent=2) + "\n")
    plot_unseen(result, CHART_FILE)

    print("\n## Leave-One-Attack-Out Unseen Attack Test (Frozen Seed 42)\n")
    table_rows = [
        [
            r["held_out_attack"],
            r["best_single_model_display"],
            f"{r['best_single_test']['percent']:.1f}% ({r['best_single_test']['flagged']}/40)",
            f"{r['combined_average_test']['percent']:.1f}% ({r['combined_average_test']['flagged']}/40)",
            f"{r['combined_safety_rule_test']['percent']:.1f}% ({r['combined_safety_rule_test']['flagged']}/40)",
            f"{r['at_least_two_rules_test']['percent']:.1f}% ({r['at_least_two_rules_test']['flagged']}/40)",
        ]
        for r in result["rows"]
    ]
    print_table(
        ["Held-out attack", "Best single (other 4 val)", "Best single", "Combined avg", "Safety rule", "Rules (2+)"],
        table_rows,
    )
    print(f"\nAverage across 5 held-out types: {result['average_percent']}")
    print(f"Saved JSON:  {OUT_FILE}")
    print(f"Saved chart: {CHART_FILE}")


if __name__ == "__main__":
    main()
