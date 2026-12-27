"""What the training notebook needs: the data, the comparison of settings and the final models.

It reads train and validation, and never opens the test part.
"""

import contextlib
import io
import json
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from ipaddress import IPv4Address
from uuid import UUID

import pandas as pd

from evaluation.evaluate import RESULTS_FOLDER, evaluate
from features.login_features import FeatureCalculator, calculate_features, trust_in
from generator.attacks import ATTACK_COUNTS
from generator.dataset import load_part, write_text
from login_event import LoginEvent
from models.base import SAVED_FOLDER

SEEDS = [42, 43, 44, 45, 46]
FINAL_SEED = 42
WORKERS = 5  # one process for each seed
MIN_GAIN = 3  # a setting must catch this many more attacks, on average, to replace a simpler one
FEW_LOGINS_TRUST = 0.5  # below this, the features of a new user are mostly neutral
TARGET_PERCENT = 40  # the best simple score, "at least two rules"
SIMPLE_SCORES = {
    "random": "Random",
    "new_ip": "New IP",
    "at_least_two_rules": "At least two rules",
    "failed_and_ip": "Failed attempts and IP",
}
# The first version of the two models (issue #14), on the same validation logins.
BEFORE = {
    "Isolation Forest": {"average": "35.2 (33.3-37.3)", "saved": 27, "types": [15, 7, 0, 1, 4]},
    "Autoencoder": {"average": "21.1 (10.7-32.0)", "saved": 19, "types": [8, 10, 0, 0, 1]},
}
EXAMPLES_FILE = "example_scores.json"


@dataclass
class TrainingData:
    harmless: list  # features of the harmless train logins, in time order
    trust: list  # how well we knew the user at each of these logins, from 0 to 1
    train_attacks: int  # how many attacks were left out of training
    validation_ids: list
    validation: list  # features of all validation logins

    def for_training(self, skip_first_logins=False):
        if not skip_first_logins:
            return self.harmless
        return [row for row, trust in zip(self.harmless, self.trust) if trust >= FEW_LOGINS_TRUST]


def prepare_data(data_folder=None):
    """Calculate the features in time order. Attacks stay in the history, but not in the training rows."""
    calculator = FeatureCalculator()
    harmless, trust, attacks = [], [], 0
    for login, label in load_part("train", with_labels=True, folder=data_folder):
        history = calculator.histories.get(login.user_id)
        login_trust = trust_in(history, login) if history else 0
        row = calculator.process(login)  # also adds the login to the history
        if label.is_attack:
            attacks += 1
        else:
            harmless.append(row)
            trust.append(login_trust)
    validation = load_part("validation", with_labels=False, folder=data_folder)
    rows = calculate_features(validation, calculator)
    return TrainingData(harmless, trust, attacks, [login.login_id for login in validation], rows)


def score_validation(model, data):
    return dict(zip(data.validation_ids, model.score(data.validation)))


def quiet_evaluate(name, scores):
    """Use the evaluation script without printing its tables or keeping its file."""
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
        return evaluate(name, scores, results_folder=folder)


def run_seeds(model_class, data, settings, seeds=SEEDS, skip_first_logins=False):
    """Train once for each seed, at the same time. Return the evaluation results, without the models."""
    run = partial(run_one_seed, model_class, data, settings, skip_first_logins)
    with ProcessPoolExecutor(WORKERS) as pool:
        return list(pool.map(run, seeds))


def run_one_seed(model_class, data, settings, skip_first_logins, seed):
    model = model_class(**settings, seed=seed).train(data.for_training(skip_first_logins))
    return quiet_evaluate(model.name, score_validation(model, data))


def caught(runs):
    """How many attacks each run caught."""
    return [result["attacks_caught"]["flagged"] for result in runs]


def average(numbers):
    return sum(numbers) / len(numbers)


def choose(options):
    """Return the name of the best option. The first one is the simplest, and stays unless the gain is clear."""
    first = next(iter(options))
    best = max(options, key=lambda name: average(caught(options[name])))
    gain = average(caught(options[best])) - average(caught(options[first]))
    return best if gain >= MIN_GAIN else first


def average_and_range(numbers, digits=1):
    return f"{average(numbers):.{digits}f} ({min(numbers):.{digits}f}-{max(numbers):.{digits}f})"


def options_table(options):
    """One line for each option: the average over the seeds, with the lowest and highest in brackets."""
    return pd.DataFrame(
        {
            "Attacks caught (of 75)": {name: average_and_range(caught(runs)) for name, runs in options.items()},
            "Attacks caught, %": {
                name: average_and_range([r["attacks_caught"]["percent"] for r in runs])
                for name, runs in options.items()
            },
            "ROC AUC": {
                name: average_and_range([r["roc_auc"] for r in runs], 2) for name, runs in options.items()
            },
        }
    )


def simple_results():
    """Return {readable name: saved validation result} of the simple scores."""
    paths = {name: RESULTS_FOLDER / f"{file}_validation.json" for file, name in SIMPLE_SCORES.items()}
    return {name: json.loads(path.read_text(encoding="utf-8")) for name, path in paths.items()}


def results_table(results):
    """One line for each {name: evaluation result}."""
    return pd.DataFrame(
        {
            name: {
                "Attacks caught, %": f"{result['attacks_caught']['percent']:.1f}",
                "Attacks caught (of 75)": result["attacks_caught"]["flagged"],
                "False alarms (of 1021)": result["false_alarms"]["flagged"],
                "ROC AUC": f"{result['roc_auc']:.2f}",
            }
            for name, result in results.items()
        }
    ).T


def before_and_after_table(results, final_runs):
    """The first version of each model, the improved one, and the best simple score."""
    lines = {}
    for name, runs in final_runs.items():
        old = BEFORE[name]
        average_after = average_and_range([run["attacks_caught"]["percent"] for run in runs])
        lines[f"{name}, before"] = [old["average"], old["saved"], *old["types"]]
        lines[f"{name}, after"] = [average_after, *caught_and_types(results[name])]
    rules = results["At least two rules"]
    lines["At least two rules"] = [f"{rules['attacks_caught']['percent']:.1f}", *caught_and_types(rules)]
    columns = ["Average of 5 seeds, %", "Saved model (of 75)", *ATTACK_COUNTS]
    return pd.DataFrame.from_dict(lines, orient="index", columns=columns)


def caught_and_types(result):
    """The attacks caught, in total and of each type."""
    return [result["attacks_caught"]["flagged"]] + [
        result["attacks_caught_by_type"][kind]["flagged"] for kind in ATTACK_COUNTS
    ]


def types_table(results):
    """How many attacks of each type were caught, for each {name: evaluation result}."""
    return pd.DataFrame(
        {
            name: {kind: result["attacks_caught_by_type"][kind]["flagged"] for kind in ATTACK_COUNTS}
            for name, result in results.items()
        }
    ).T


def seeds_by_type_table(final_runs):
    """The average and range over the seeds, for each attack type and {model name: runs}."""
    return pd.DataFrame(
        {
            name: {
                kind: average_and_range([r["attacks_caught_by_type"][kind]["flagged"] for r in runs])
                for kind in ATTACK_COUNTS
            }
            for name, runs in final_runs.items()
        }
    ).T


def false_alarms_table(results):
    """Which harmless logins were flagged, for each {name: evaluation result}."""
    return pd.DataFrame(
        {
            name: {kind: count["flagged"] for kind, count in result["false_alarms_by_type"].items()}
            for name, result in results.items()
        }
    ).T


def verdict(name, runs):
    """Say honestly if a model beats the simple rules, on average and in how many of the runs."""
    percents = [result["attacks_caught"]["percent"] for result in runs]
    wins = sum(percent > TARGET_PERCENT for percent in percents)
    answer = "beats" if average(percents) > TARGET_PERCENT else "does NOT beat"
    return (
        f"{name} {answer} the simple rules: {average(percents):.1f}% on average against {TARGET_PERCENT}%. "
        f"It was above {TARGET_PERCENT}% in {wins} of {len(percents)} runs."
    )


def save_final(model, data):
    """Keep the evaluation result of this model, and save it with its threshold. Return the result."""
    with contextlib.redirect_stdout(io.StringIO()):
        result = evaluate(model.name, score_validation(model, data))
    model.save(SAVED_FOLDER / model.name, result["threshold"])
    return result


def example_logins():
    """Made-up logins of one user: 40 ordinary days, and then two ordinary and three unusual logins."""
    usual = {
        "user_id": "example_user", "city": "Tel Aviv", "country": "IL", "device": "MacBook",
        "browser": "Chrome", "isp": "Bezeq", "ip_address": IPv4Address("79.176.0.1"), "failed_attempts": 0,
    }  # fmt: skip
    changes = [{}] * 41 + [
        {"failed_attempts": 1},
        {"ip_address": IPv4Address("5.28.1.1"), "device": "iPad"},
        {"failed_attempts": 6, "ip_address": IPv4Address("5.28.1.2")},
        {"ip_address": IPv4Address("5.28.1.3"), "city": "Haifa", "isp": "Partner", "device": "iPhone"},
    ]
    start = datetime.fromisoformat("2026-03-01T09:00:00+02:00")
    return [
        LoginEvent(login_id=UUID(int=day + 1), timestamp=start + timedelta(days=day), **(usual | change))
        for day, change in enumerate(changes)
    ]


def example_features():
    """The features of the last five example logins."""
    return calculate_features(example_logins())[-5:]


def save_example_scores(models, folder=SAVED_FOLDER):
    """Save the expected scores of the example logins, so a test can check them on every computer."""
    scores = {model.name: model.score(example_features()) for model in models}
    write_text(folder / EXAMPLES_FILE, json.dumps(scores, indent=2) + "\n")
    return scores
