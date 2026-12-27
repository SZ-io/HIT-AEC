"""Repeat the Lab 2 baseline with new seeds, to see how much its results change.

From src/aec: python -m baseline.stability
"""
import json
import platform
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

from baseline.autoencoder import run_autoencoder
from baseline.data import load_data, split_data
from baseline.isolation_forest import run_isolation_forest
from baseline.run import LIBRARIES, count_results

STABILITY_FILE = Path(__file__).parent / "stability_results.json"
IF_RUNS = 100
AE_RUNS = 20   # the Autoencoder is slow, so it uses only the first 20 datasets
AE_WORKERS = 4   # how many Autoencoder runs train at the same time
GOOD_RUN = 5   # the lab caught 5 of 8


def make_seeds(run):
    """Four fixed seeds per run (run = 0, 1, 2...). None of them is a seed the lab used."""
    return {"base": 1000 + run, "harder": 2000 + run, "split": 3000 + run, "model": 4000 + run}


def make_split(run):
    seeds = make_seeds(run)
    df, _ = load_data(seeds["base"], seeds["harder"])
    return split_data(df, seeds["split"])


def unknown_ip_rule(train_df, test_df):
    """Flag every login whose IP is not in the normal training logins (1 = attack)."""
    known_ips = train_df.loc[train_df["is_attack"] == 0, "ip_address"]
    return (~test_df["ip_address"].isin(known_ips)).astype(int).to_numpy()


def run_if_and_rule(run):
    train_df, _, test_df = make_split(run)
    y_test = test_df["is_attack"]
    if_pred = run_isolation_forest(train_df, test_df, make_seeds(run)["model"])
    return count_results(y_test, if_pred), count_results(y_test, unknown_ip_rule(train_df, test_df))


def run_ae(run):
    train_df, val_df, test_df = make_split(run)
    ae_pred, _ = run_autoencoder(train_df, val_df, test_df, make_seeds(run)["model"])
    return count_results(test_df["is_attack"], ae_pred)


def summarize(runs):
    summary = {"runs": len(runs)}
    for name in ["caught", "false_alarms"]:
        values = [run[name] for run in runs]
        summary[name] = {"average": round(sum(values) / len(values), 2), "lowest": min(values), "highest": max(values)}
    summary[f"runs_with_{GOOD_RUN}_or_more_caught"] = sum(run["caught"] >= GOOD_RUN for run in runs)
    return summary


def measure_stability(if_runs=IF_RUNS, ae_runs=AE_RUNS):
    if_results, rule_results = zip(*[run_if_and_rule(run) for run in range(if_runs)])
    summary = {
        "isolation_forest": summarize(if_results),
        "unknown_ip_rule": summarize(rule_results),
    }
    each_run = {"isolation_forest": if_results, "unknown_ip_rule": rule_results}

    if ae_runs > 0:
        with ProcessPoolExecutor(AE_WORKERS) as pool:
            ae_results = list(pool.map(run_ae, range(ae_runs)))
        # Compare the two models only on the datasets that both of them ran on.
        summary["same_datasets_comparison"] = {
            "isolation_forest": summarize(if_results[:ae_runs]),
            "autoencoder": summarize(ae_results),
        }
        each_run["autoencoder"] = ae_results

    return {
        "test_logins": 208,
        "test_attacks": 8,
        "summary": summary,
        "seeds_of_first_run": make_seeds(0),   # each later run adds 1 to every seed
        "each_run": each_run,
        "versions": {"python": platform.python_version(), **{lib: version(lib) for lib in LIBRARIES}},
    }


def main():
    results = measure_stability()
    STABILITY_FILE.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(results["summary"], indent=2))


if __name__ == "__main__":
    main()
