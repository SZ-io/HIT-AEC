"""Aggregates 4-level user friction across 5 seeds and benchmarks CPU vs optional GPU speed.

From src/aec:
    python -m evaluation.friction_speed
    python -m evaluation.friction_speed --gpu-results path/to/gpu_bench.json
"""

import argparse
import json
import math
import platform
import tempfile
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluation.combine_eval import available_models
from evaluation.final_test import ATTACK_TYPES, CHARTS_DIR, FINAL_TEST_DIR, FROZEN_SEED, HARMLESS_TYPES, SEEDS
from features.login_features import FeatureCalculator, calculate_features
from generator.data_check import print_table
from generator.dataset import load_part, write_text
from models.charts import GRID, TEXT
from service.decision import DECISIONS
from service.detector import Detector
from service.storage import Storage

OUT_FILE = FINAL_TEST_DIR / "friction_speed.json"
CHART_FILE = CHARTS_DIR / "cpu_vs_gpu.png"


def _summary_stats(samples_ms):
    ordered = sorted(samples_ms)
    n = len(ordered)
    mean = sum(ordered) / n
    median = ordered[n // 2] if n % 2 == 1 else 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])
    p95_idx = min(n - 1, math.ceil(0.95 * n) - 1)
    return {
        "count": n,
        "mean_ms": round(mean, 4),
        "median_ms": round(median, 4),
        "p95_ms": round(ordered[p95_idx], 4),
    }


def aggregate_friction(final_test_dir=FINAL_TEST_DIR, seeds=SEEDS):
    loaded = []
    for seed in seeds:
        path = Path(final_test_dir) / f"seed_{seed}" / "decision_levels_test.json"
        if not path.exists():
            raise FileNotFoundError(f"Missing {path}. Run: python -m evaluation.final_test")
        loaded.append(json.loads(path.read_text(encoding="utf-8")))

    def avg_counts(group_key, sub_key=None):
        result = {}
        for d in DECISIONS:
            vals = [
                (item[group_key][sub_key][d] if sub_key else item[group_key][d])
                for item in loaded
            ]
            result[d] = round(sum(vals) / len(vals), 2)
        total = sum(result.values())
        percents = {d: round(100.0 * result[d] / total, 2) if total else 0.0 for d in DECISIONS}
        return {"mean_count": result, "total": round(total, 2), "mean_percent": percents}

    overall_h = avg_counts("by_decision_overall", "harmless")
    overall_a = avg_counts("by_decision_overall", "attacks")
    by_harmless = {kind: avg_counts("by_harmless_type", kind) for kind in HARMLESS_TYPES}
    by_attack = {kind: avg_counts("by_attack_type", kind) for kind in ATTACK_TYPES}

    return {
        "seeds": list(seeds),
        "overall": {"harmless": overall_h, "attacks": overall_a},
        "by_harmless_type": by_harmless,
        "by_attack_type": by_attack,
    }


def benchmark_cpu_models(models, test_logins, test_features, single_count=120):
    """Measure per-login (batch=1) and full-batch CPU inference latency for every committed model."""
    results = {}
    sample_logins = test_logins[:single_count]
    sample_features = test_features[:single_count]

    for model in models:
        is_raw = getattr(model, "uses_raw_logins", False)
        single_items = sample_logins if is_raw else sample_features
        all_items = test_logins if is_raw else test_features

        # Warmup
        model.score([single_items[0]])

        singles = []
        for item in single_items:
            t0 = time.perf_counter()
            model.score([item])
            singles.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        model.score(all_items)
        batch_ms = (time.perf_counter() - t0) * 1000.0

        results[model.name] = {
            "uses_raw_logins": is_raw,
            "single_login": _summary_stats(singles),
            "batch_all_test": {
                "logins": len(all_items),
                "total_ms": round(batch_ms, 2),
                "ms_per_login": round(batch_ms / len(all_items), 4),
            },
        }
    return results


def benchmark_full_detector(models, train_logins, val_logins, test_logins, sample_count=150):
    """Measure full Detector.score() latency (features + 6 models + calibration + decision + explanation)."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bench.db"
        storage = Storage(db_path)
        detector = Detector(storage, models, first_logins=lambda: train_logins + val_logins)

        # Warmup one login
        detector.score(test_logins[0])

        latencies = []
        for login in test_logins[1 : sample_count + 1]:
            t0 = time.perf_counter()
            detector.score(login)
            latencies.append((time.perf_counter() - t0) * 1000.0)
        storage.close()
    return _summary_stats(latencies)


def plot_cpu_vs_gpu(data, out_path):
    """Render CPU vs GPU chart if GPU benchmark results exist; otherwise CPU model latency chart."""
    gpu = data.get("gpu_benchmark")
    fig, axes = plt.subplots(1, 2 if gpu else 1, figsize=(12.2 if gpu else 8.5, 4.8), layout="constrained")
    fig.patch.set_facecolor("white")

    if gpu:
        ax_train, ax_inf = axes
        # Left: Training time (150 epochs, 3,104 rows) — CPU vs CUDA GPU.
        labels = []
        cpu_times = []
        gpu_times = []
        for entry in gpu["training"]:
            labels.append(f"{entry['model']}\n({entry['dtype']}, bs={entry['batch_size']})")
            cpu_times.append(entry["cpu_seconds"])
            gpu_times.append(entry["gpu_seconds"])
        x = list(range(len(labels)))
        w = 0.36
        b1 = ax_train.bar([i - w / 2 for i in x], cpu_times, w, color="#257de0", label="CPU", zorder=3)
        b2 = ax_train.bar([i + w / 2 for i in x], gpu_times, w, color="#00b894", label=f"GPU ({gpu['gpu_name']})", zorder=3)
        ax_train.bar_label(b1, fmt="%.1fs", padding=2, fontsize=7.5)
        ax_train.bar_label(b2, fmt="%.1fs", padding=2, fontsize=7.5)
        ax_train.set_xticks(x, labels, fontsize=8)
        ax_train.set_title("Training Time: 150 Epochs on 3,104 Logins (Lower = Faster)", loc="left", fontsize=10.5, fontweight="bold")
        ax_train.set_ylabel("Seconds", color=TEXT)
        ax_train.spines[["top", "right", "left"]].set_visible(False)
        ax_train.spines["bottom"].set_color(GRID)
        ax_train.grid(axis="y", color=GRID, zorder=0)
        ax_train.legend(frameon=False, fontsize=8.5)

        # Right: Inference ms/login across batch sizes (log scale) for Autoencoder float32.
        inf_ae = [row for row in gpu["inference"] if row["model"] == "Autoencoder" and row["dtype"] == "float32"]
        inf_ae.sort(key=lambda r: r["batch_size"])
        bs_labels = [str(r["batch_size"]) for r in inf_ae]
        bx = list(range(len(bs_labels)))
        ax_inf.plot(bx, [r["cpu_ms_per_login"] for r in inf_ae], marker="o", linewidth=2, color="#257de0", label="CPU (float32)")
        ax_inf.plot(bx, [r["gpu_ms_per_login"] for r in inf_ae], marker="s", linewidth=2, color="#00b894", label="GPU (float32)")
        ax_inf.set_yscale("log")
        ax_inf.set_xticks(bx, [f"batch={b}" for b in bs_labels], fontsize=9)
        ax_inf.set_title("Autoencoder Inference Latency per Login (Log Scale)", loc="left", fontsize=10.5, fontweight="bold")
        ax_inf.set_ylabel("ms / login (lower = faster)", color=TEXT)
        ax_inf.spines[["top", "right", "left"]].set_visible(False)
        ax_inf.spines["bottom"].set_color(GRID)
        ax_inf.grid(axis="y", which="both", color=GRID, zorder=0)
        ax_inf.legend(frameon=False, fontsize=8.5)
    else:
        ax = axes
        names = list(data["cpu_models"].keys())
        means = [data["cpu_models"][n]["single_login"]["mean_ms"] for n in names]
        bars = ax.barh(names[::-1], means[::-1], color="#257de0", height=0.55, zorder=3)
        ax.bar_label(bars, fmt="%.2f ms", padding=4, fontsize=8.5)
        ax.set_title("CPU Single-Login Latency per Model (No GPU Benchmark Supplied)", loc="left", fontsize=11, fontweight="bold")
        ax.set_xlabel("Mean latency (ms / login)", color=TEXT)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.grid(axis="x", color=GRID, zorder=0)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Aggregate 4-level friction and benchmark CPU vs GPU speed.")
    parser.add_argument("--gpu-results", default=None, help="Optional JSON path from the isolated CUDA GPU benchmark.")
    options = parser.parse_args()

    friction = aggregate_friction(FINAL_TEST_DIR, SEEDS)

    train_logins = load_part("train", with_labels=False)
    val_logins = load_part("validation", with_labels=False)
    test_logins = load_part("test", with_labels=False)

    calculator = FeatureCalculator()
    calculate_features(train_logins + val_logins, calculator)
    test_features = calculate_features(test_logins, calculator)

    models = available_models()
    cpu_models = benchmark_cpu_models(models, test_logins, test_features)
    detector_cpu = benchmark_full_detector(models, train_logins, val_logins, test_logins)

    gpu_data = None
    if options.gpu_results:
        gpu_path = Path(options.gpu_results)
        gpu_data = json.loads(gpu_path.read_text(encoding="utf-8"))

    payload = {
        "hardware": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "python": platform.python_version(),
        },
        "friction_5_seed_test": friction,
        "cpu_models": cpu_models,
        "full_detector_cpu": detector_cpu,
        "gpu_benchmark": gpu_data,
        "frozen_seed": FROZEN_SEED,
    }
    write_text(OUT_FILE, json.dumps(payload, indent=2) + "\n")
    plot_cpu_vs_gpu(payload, CHART_FILE)

    print("\n## 4-Level User Friction on Final Test (5-Seed Mean)\n")
    print_table(
        ["Decision", "Harmless logins", "Attacks"],
        [
            [
                d,
                f"{friction['overall']['harmless']['mean_count'][d]:.1f} ({friction['overall']['harmless']['mean_percent'][d]:.1f}%)",
                f"{friction['overall']['attacks']['mean_count'][d]:.1f} ({friction['overall']['attacks']['mean_percent'][d]:.1f}%)",
            ]
            for d in DECISIONS
        ],
    )

    print("\n## CPU Inference Latency per Model (Single Login & Full Test Batch)\n")
    print_table(
        ["Model", "Single mean (ms)", "Single p95 (ms)", "Batch ms/login"],
        [
            [
                name,
                f"{info['single_login']['mean_ms']:.3f}",
                f"{info['single_login']['p95_ms']:.3f}",
                f"{info['batch_all_test']['ms_per_login']:.4f}",
            ]
            for name, info in cpu_models.items()
        ],
    )
    print(
        f"\nFull Detector.score() (all 6 models + features + calibration + explanation): "
        f"mean={detector_cpu['mean_ms']:.3f} ms, median={detector_cpu['median_ms']:.3f} ms, "
        f"p95={detector_cpu['p95_ms']:.3f} ms / login"
    )
    print(f"Saved JSON:  {OUT_FILE}")
    print(f"Saved chart: {CHART_FILE}")


if __name__ == "__main__":
    main()
