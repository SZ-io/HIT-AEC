"""Evaluates the suspicion scores of any model, always in the same way. README.md explains how to use it.

From src/aec: python -m evaluation.evaluate --name my_model --scores scores.json
It uses validation. --final-test is only for the final evaluation (issue #31).
"""

import argparse
import json
import re
from pathlib import Path

from evaluation.metrics import FALSE_ALARM_LIMIT, check_scores, choose_threshold, measure
from generator.data_check import group_logins, print_table
from generator.dataset import load_part, write_text

RESULTS_FOLDER = Path(__file__).parent / "results"


def evaluate(name, scores, final_test=False, data_folder=None, results_folder=RESULTS_FOLDER):
    """Evaluate {login_id: score}, print the tables, save the result as JSON and return it.

    The threshold is chosen on validation. The final test reuses the one saved under the same name.
    """
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError(f"the name may have only small letters, digits and _, because it is a file name: {name}")
    part = "test" if final_test else "validation"
    # Before the test part is opened, so that a missing threshold stops everything.
    threshold = saved_threshold(name, results_folder) if final_test else None
    groups = group_logins(load_part(part, with_labels=True, folder=data_folder))
    scores = check_scores(scores, groups["All attacks"] + groups["All harmless"])
    if not final_test:
        threshold = choose_threshold([scores[str(login_id)] for login_id in groups["All harmless"]])
    result = {"name": name, "part": part, **measure(groups, scores, threshold)}
    print_result(result)
    save_result(result, results_folder)
    return result


def result_file(name, part, results_folder):
    return Path(results_folder) / f"{name}_{part}.json"


def saved_threshold(name, results_folder):
    path = result_file(name, "validation", results_folder)
    if not path.exists():
        raise FileNotFoundError(f"There is no validation result for {name}. Evaluate it on validation first.")
    return json.loads(path.read_text(encoding="utf-8"))["threshold"]


def save_result(result, results_folder):
    path = result_file(result["name"], result["part"], results_folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(result, indent=2) + "\n")


def read_scores(path):
    """Read a JSON file like {"login_id": score}."""

    def no_repeated_ids(pairs):
        scores = dict(pairs)
        if len(scores) != len(pairs):
            raise ValueError(f"a login has more than one score in {path}")
        return scores

    scores = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=no_repeated_ids)
    if not isinstance(scores, dict):
        raise ValueError(f'{path} must look like {{"login_id": score}}')
    return scores


def as_text(count):
    """For example: 60.0% (9 of 15)."""
    if count["total"] == 0:
        return "no logins"
    return f"{count['percent']:.1f}% ({count['flagged']} of {count['total']})"


def print_result(result):
    title = f"{result['name']}, {result['part']}"
    print(f"## {title}: main result\n")
    print_table(
        ["Attacks caught", "False alarms", "ROC AUC"],
        [[as_text(result["attacks_caught"]), as_text(result["false_alarms"]), f"{result['roc_auc']:.2f}"]],
    )
    if result["part"] == "validation":
        print(f"What it means: the attacks caught when at most {FALSE_ALARM_LIMIT}% of harmless logins are flagged.")
    else:
        print("What it means: the threshold comes from validation, so the false alarms here can be above or below "
              f"{FALSE_ALARM_LIMIT}%.")
    print("ROC AUC looks at all thresholds together: 0.5 is guessing and 1 is perfect.\n")

    print(f"## {title}: attacks caught by type\n")
    print_table(["Attack type", "Caught"], [[k, as_text(v)] for k, v in result["attacks_caught_by_type"].items()])
    print("What it means: which attacks are found, and which are missed.\n")

    print(f"## {title}: false alarms by type\n")
    print_table(["Harmless login", "Flagged"], [[k, as_text(v)] for k, v in result["false_alarms_by_type"].items()])
    print("What it means: which real users would be bothered. The surprise groups are small, so one login matters.\n")


def main():
    parser = argparse.ArgumentParser(description="Evaluate the suspicion scores of one model.")
    parser.add_argument("--name", required=True, help="the name of the result, like isolation_forest")
    parser.add_argument("--scores", required=True, help='a JSON file like {"login_id": score}')
    parser.add_argument("--final-test", action="store_true", help="use test. Only for the final evaluation (#31)")
    options = parser.parse_args()
    try:
        evaluate(options.name, read_scores(options.scores), options.final_test)
    except (FileNotFoundError, ValueError) as error:
        raise SystemExit(str(error))  # only the message, without the long Python error


if __name__ == "__main__":
    main()
