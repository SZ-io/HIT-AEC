"""Run the full Lab 2 baseline and save the results. From src/aec: python -m baseline.run"""
import json
import platform
from importlib.metadata import version
from pathlib import Path

from sklearn.metrics import confusion_matrix

from baseline.autoencoder import run_autoencoder
from baseline.data import load_data, split_data
from baseline.isolation_forest import run_isolation_forest

RESULTS_FILE = Path(__file__).parent / "results.json"
LIBRARIES = ["numpy", "pandas", "Faker", "scikit-learn", "keras", "torch"]


def count_results(y_test, pred):
    tn, fp, fn, tp = confusion_matrix(y_test, pred).ravel()
    return {"flagged": int(tp + fp), "caught": int(tp), "missed": int(fn), "false_alarms": int(fp)}


def main():
    df, _ = load_data()
    train_df, val_df, test_df = split_data(df)
    y_test = test_df["is_attack"].to_numpy()

    if_pred = run_isolation_forest(train_df, test_df)
    ae_pred, ae_details = run_autoencoder(train_df, val_df, test_df)

    results = {
        "test_logins": len(y_test),
        "test_attacks": int(y_test.sum()),
        "isolation_forest": count_results(y_test, if_pred),
        "autoencoder": {**count_results(y_test, ae_pred), **ae_details},
        "agreement_percent": round(float((if_pred == ae_pred).mean()) * 100, 2),
        "flagged_by_both": int(((if_pred == 1) & (ae_pred == 1)).sum()),
        "versions": {"python": platform.python_version(), **{lib: version(lib) for lib in LIBRARIES}},
    }
    text = json.dumps(results, indent=2)
    RESULTS_FILE.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
