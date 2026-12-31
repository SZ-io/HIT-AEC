"""Builds the ablation table and chart from the frozen 5-seed final test summary (no re-tuning).

Stages:
1. Simple rules (at least two rules)
2. Isolation Forest (single best-known classical model)
3. Classical family (IF + LOF + GMM average)
4. Classical + Neural families (+ AE + VAE average)
5. + Compression family (all 6 models average)
6. + Safety rule (>0.99 in 2+ families)

From src/aec: python -m evaluation.ablation
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from generator.attacks import ATTACK_COUNTS
from generator.data_check import print_table
from generator.dataset import write_text
from models.charts import GRID, TEXT

FINAL_TEST_DIR = Path(__file__).parent / "final_test"
CHARTS_DIR = Path(__file__).parent.parent / "docs" / "charts"
SUMMARY_FILE = FINAL_TEST_DIR / "summary.json"
OUT_FILE = FINAL_TEST_DIR / "ablation.json"
CHART_FILE = CHARTS_DIR / "ablation.png"

STAGES = [
    ("at_least_two_rules", "1. Simple rules\n(2+ rules)", "#00b894"),
    ("isolation_forest", "2. Isolation\nForest", "#257de0"),
    ("classical_only", "3. Classical family\n(IF + LOF + GMM)", "#5f27cd"),
    ("classical_plus_neural", "4. + Neural family\n(+ AE + VAE)", "#f47230"),
    ("combined_average", "5. + Compression\n(6-model avg)", "#6c5ce7"),
    ("combined_safety_rule", "6. + Safety rule\n(>0.99, 2+ families)", "#0984e3"),
]


def build_ablation(summary):
    attack_types = list(ATTACK_COUNTS)
    rows = []
    prev_pct = None
    prev_auc = None
    for key, label, color in STAGES:
        m = summary["methods"][key]
        caught_pct = m["attacks_caught_percent"]["mean"]
        auc = m["roc_auc"]["mean"]
        delta_pct = 0.0 if prev_pct is None else round(caught_pct - prev_pct, 2)
        delta_auc = 0.0 if prev_auc is None else round(auc - prev_auc, 4)
        rows.append({
            "key": key,
            "label": label.replace("\n", " "),
            "short_label": label,
            "color": color,
            "attacks_caught_percent": m["attacks_caught_percent"],
            "false_alarms_percent": m["false_alarms_percent"],
            "roc_auc": m["roc_auc"],
            "delta_caught_pp_from_previous": delta_pct,
            "delta_auc_from_previous": delta_auc,
            "by_attack_type": {
                at: m["attacks_caught_by_type"][at]["percent"]["mean"] for at in attack_types
            },
        })
        prev_pct = caught_pct
        prev_auc = auc
    return {"part": "test", "seeds": summary["seeds"], "stages": rows}


def plot_ablation(ablation, out_path):
    stages = ablation["stages"]
    labels = [s["short_label"] for s in stages]
    means = [s["attacks_caught_percent"]["mean"] for s in stages]
    err_lo = [max(0.0, s["attacks_caught_percent"]["mean"] - s["attacks_caught_percent"]["min"]) for s in stages]
    err_hi = [max(0.0, s["attacks_caught_percent"]["max"] - s["attacks_caught_percent"]["mean"]) for s in stages]
    fars = [s["false_alarms_percent"]["mean"] for s in stages]
    aucs = [s["roc_auc"]["mean"] for s in stages]
    colors = [s["color"] for s in stages]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), layout="constrained", gridspec_kw={"width_ratios": [1.5, 1]})
    fig.patch.set_facecolor("white")

    # Left panel: Attack recall (%) with min-max error bars.
    ax1.set_title("Ablation on Final Test: Attacks Caught (%)", loc="left", fontsize=11.5, fontweight="bold", color="#1f2937")
    x = list(range(len(stages)))
    bars = ax1.bar(
        x,
        means,
        width=0.58,
        color=colors,
        yerr=[err_lo, err_hi],
        capsize=4,
        error_kw={"elinewidth": 1.1, "ecolor": "#374151"},
        zorder=3,
    )
    for bar, mean, hi, far in zip(bars, means, err_hi, fars):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + hi + 1.8,
            f"{mean:.1f}%\n(FAR {far:.2f}%)",
            ha="center",
            va="bottom",
            fontsize=8,
            color="#1f2937",
        )
    ax1.set_xticks(x, labels, fontsize=8.0, color="#1f2937")
    ax1.set_ylim(0, 78)
    ax1.set_ylabel("Attacks caught (%)", color=TEXT)
    ax1.spines[["top", "right", "left"]].set_visible(False)
    ax1.spines["bottom"].set_color(GRID)
    ax1.tick_params(length=0, colors=TEXT)
    ax1.grid(axis="y", color=GRID, zorder=0)

    # Right panel: ROC AUC across stages.
    ax2.set_title("Ablation on Final Test: ROC AUC", loc="left", fontsize=11.5, fontweight="bold", color="#1f2937")
    ax2.plot(x, aucs, color="#1f2937", linewidth=2, marker="o", markersize=8, zorder=3)
    for xi, auc, color in zip(x, aucs, colors):
        ax2.scatter([xi], [auc], color=color, s=90, zorder=4)
        ax2.text(xi, auc + 0.018, f"{auc:.3f}", ha="center", va="bottom", fontsize=8.5, color="#1f2937")
    ax2.set_xticks(x, [f"S{i + 1}" for i in x], fontsize=9, color="#1f2937")
    ax2.set_ylim(0.55, 1.03)
    ax2.set_ylabel("ROC AUC", color=TEXT)
    ax2.spines[["top", "right", "left"]].set_visible(False)
    ax2.spines["bottom"].set_color(GRID)
    ax2.tick_params(length=0, colors=TEXT)
    ax2.grid(axis="y", color=GRID, zorder=0)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    if not SUMMARY_FILE.exists():
        raise SystemExit(f"Missing {SUMMARY_FILE}. Run: python -m evaluation.final_test")
    summary = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
    ablation = build_ablation(summary)
    write_text(OUT_FILE, json.dumps(ablation, indent=2) + "\n")
    plot_ablation(ablation, CHART_FILE)

    print("\n## Ablation Study (5-Seed Final Test Mean)\n")
    rows = [
        [
            s["label"],
            f"{s['attacks_caught_percent']['mean']:.1f}% ({s['attacks_caught_percent']['min']:.1f}-{s['attacks_caught_percent']['max']:.1f})",
            f"{s['delta_caught_pp_from_previous']:+.1f} pp",
            f"{s['false_alarms_percent']['mean']:.2f}%",
            f"{s['roc_auc']['mean']:.3f}",
        ]
        for s in ablation["stages"]
    ]
    print_table(["Stage", "Test Caught (min-max)", "Step Change", "Test FAR", "Test AUC"], rows)
    print(f"\nSaved ablation JSON:  {OUT_FILE}")
    print(f"Saved ablation chart: {CHART_FILE}")


if __name__ == "__main__":
    main()
