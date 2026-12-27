import json
import math
import random
import sys
from datetime import datetime, timedelta
from uuid import UUID

import pytest

from evaluation import evaluate as evaluate_module
from evaluation.evaluate import as_text, evaluate, read_scores
from evaluation.metrics import check_scores, choose_threshold
from evaluation.simple_scores import failed_and_ip_score, random_scores
from features.login_features import NEUTRAL_VALUES, LoginFeatures
from generator.attacks import ATTACK_COUNTS
from generator.dataset import labels_file, logins_file, write_records
from generator.surprises import SURPRISE_PERCENT
from login_event import LoginEvent, LoginLabel

START = datetime.fromisoformat("2026-05-12T09:00:00+03:00")
# 300 harmless logins, so 3 of them may be flagged, and 10 attacks: 2 of each type.
SCENARIOS = ["normal"] * 292 + [*SURPRISE_PERCENT] * 2 + [*ATTACK_COUNTS] * 2


def make_login(login_id, hours):
    details = {
        "login_id": str(login_id),
        "user_id": "user_01",
        "timestamp": (START + timedelta(hours=hours)).isoformat(),
        "city": "Tel Aviv",
        "country": "IL",
        "device": "MacBook",
        "browser": "Chrome",
        "isp": "Bezeq",
        "ip_address": "79.176.0.1",
        "failed_attempts": 0,
    }
    return LoginEvent.model_validate_json(json.dumps(details))


def save_part(folder, part, first_id):
    """Save a small made-up part. Return {login_id: scenario}."""
    scenarios = {UUID(int=first_id + number): scenario for number, scenario in enumerate(SCENARIOS)}
    logins = [make_login(login_id, hours) for hours, login_id in enumerate(scenarios)]
    labels = [
        LoginLabel(
            login_id=login_id,
            is_attack=scenario in ATTACK_COUNTS,
            attack_type=scenario if scenario in ATTACK_COUNTS else None,
            scenario=scenario,
        )
        for login_id, scenario in scenarios.items()
    ]
    write_records(logins_file(folder, part), logins)
    write_records(labels_file(folder, part), labels)
    return scenarios


@pytest.fixture
def data(tmp_path):
    """Two made-up parts, and the folders to pass to evaluate."""
    folders = {"data_folder": tmp_path, "results_folder": tmp_path / "results"}
    return save_part(tmp_path, "validation", 1000), save_part(tmp_path, "test", 5000), folders


def perfect_scores(scenarios):
    return {login_id: float(scenario in ATTACK_COUNTS) for login_id, scenario in scenarios.items()}


def test_perfect_scores_catch_everything(data):
    validation, _, folders = data
    result = evaluate("perfect", perfect_scores(validation), **folders)
    assert result["attacks_caught"] == {"flagged": 10, "total": 10, "percent": 100}
    assert result["false_alarms"] == {"flagged": 0, "total": 300, "percent": 0}
    assert result["roc_auc"] == 1
    assert all(count["flagged"] == 2 for count in result["attacks_caught_by_type"].values())


def test_random_scores_are_guessing(data):
    validation, _, folders = data
    result = evaluate("random", random_scores(validation), **folders)
    assert result["false_alarms"]["flagged"] == 3
    assert result["attacks_caught"]["flagged"] <= 2
    assert 0.2 < result["roc_auc"] < 0.8


def test_results_by_type(data):
    validation, _, folders = data
    # Only the mimic attacks and the business trips look suspicious.
    scores = {login_id: float(scenario in ("mimic", "business_trip")) for login_id, scenario in validation.items()}
    result = evaluate("by_type", scores, **folders)
    caught = {name: count["flagged"] for name, count in result["attacks_caught_by_type"].items()}
    assert caught == {name: 2 if name == "mimic" else 0 for name in ATTACK_COUNTS}
    alarms = {name: count["flagged"] for name, count in result["false_alarms_by_type"].items()}
    assert alarms == {name: 2 if name == "business_trip" else 0 for name in ["normal", *SURPRISE_PERCENT]}


@pytest.mark.parametrize(
    "harmless, flagged",
    [
        ([0.5] * 300, 0),
        ([1.0] * 3 + [0.0] * 297, 3),
        ([1.0] * 4 + [0.0] * 296, 0),  # 4 equal scores: flagging all of them would be more than 1%
        ([2.0] * 2 + [1.0] * 5 + [0.0] * 293, 2),
        ([float(number) for number in range(1021)], 10),
        ([float(number) for number in range(99)], 0),  # 1% of 99 is less than one login
    ],
)
def test_equal_scores_never_pass_the_limit(harmless, flagged):
    threshold = choose_threshold(harmless)
    assert sum(score > threshold for score in harmless) == flagged


def test_the_same_score_for_every_login_flags_nothing(data):
    validation, _, folders = data
    result = evaluate("equal", dict.fromkeys(validation, 0.5), **folders)
    assert result["attacks_caught"]["flagged"] == result["false_alarms"]["flagged"] == 0
    assert result["roc_auc"] == 0.5


def test_final_test_reuses_the_validation_threshold(data):
    validation, test, folders = data
    numbers = random.Random(1)
    saved = evaluate("model", {login_id: numbers.random() for login_id in validation}, **folders)
    # In test, 30 normal logins get a high score, so the real rate is 10% and not 1%.
    normal = [login_id for login_id, scenario in test.items() if scenario == "normal"]
    scores = perfect_scores(test) | dict.fromkeys(normal[:30], 1.0)
    result = evaluate("model", scores, final_test=True, **folders)
    assert result["part"] == "test"
    assert result["threshold"] == saved["threshold"]
    assert result["false_alarms"] == {"flagged": 30, "total": 300, "percent": 10}
    assert result["attacks_caught"]["flagged"] == 10


def test_final_test_needs_a_validation_result(data):
    _, test, folders = data
    with pytest.raises(FileNotFoundError, match="validation first"):
        evaluate("model", perfect_scores(test), final_test=True, **folders)


def test_validation_never_opens_test(data, tmp_path):
    validation, _, folders = data
    logins_file(tmp_path, "test").unlink()
    labels_file(tmp_path, "test").unlink()
    assert evaluate("model", perfect_scores(validation), **folders)["part"] == "validation"


def test_the_result_is_saved(data):
    validation, _, folders = data
    result = evaluate("model", perfect_scores(validation), **folders)
    assert json.loads((folders["results_folder"] / "model_validation.json").read_text()) == result


def test_the_name_must_fit_a_file_name(data):
    validation, _, folders = data
    with pytest.raises(ValueError, match="file name"):
        evaluate("../model", perfect_scores(validation), **folders)


@pytest.mark.parametrize("bad", [None, math.nan, math.inf, -math.inf, "high"])
def test_missing_and_infinite_scores_are_errors(bad):
    with pytest.raises(ValueError, match="missing or infinite"):
        check_scores({"a": 1, "b": bad}, ["a", "b"])


def test_scores_must_match_the_labels():
    with pytest.raises(ValueError, match="1 logins have no score, and 0 scores"):
        check_scores({"a": 1}, ["a", "b"])
    with pytest.raises(ValueError, match="0 logins have no score, and 1 scores"):
        check_scores({"a": 1, "b": 1, "c": 1}, ["a", "b"])


def test_a_login_with_two_scores_is_an_error(tmp_path):
    login_id = UUID(int=1)
    with pytest.raises(ValueError, match="more than one score"):
        check_scores({login_id: 1, str(login_id): 2}, [login_id])
    path = tmp_path / "scores.json"
    path.write_text('{"a": 1, "a": 2}')
    with pytest.raises(ValueError, match="more than one score"):
        read_scores(path)


@pytest.mark.parametrize("extra, final_test", [([], False), (["--final-test"], True)])
def test_the_command_uses_test_only_with_the_option(tmp_path, monkeypatch, extra, final_test):
    path = tmp_path / "scores.json"
    path.write_text('{"a": 1}')
    calls = []
    monkeypatch.setattr(evaluate_module, "evaluate", lambda *arguments: calls.append(arguments))
    monkeypatch.setattr(sys, "argv", ["evaluate", "--name", "model", "--scores", str(path), *extra])
    evaluate_module.main()
    assert calls == [("model", {"a": 1}, final_test)]


def test_counts_as_text():
    assert as_text({"flagged": 9, "total": 15, "percent": 60.0}) == "60.0% (9 of 15)"


@pytest.mark.parametrize("failed, ip_uses, expected", [(0, 10, 0), (0, 0, 1), (2, 10, 0.5), (9, 0, 2)])
def test_failed_and_ip_score(failed, ip_uses, expected):
    usual = NEUTRAL_VALUES | {"failed_24h": 0, "failed_7d": 0, "travel_speed_kmh": 0}
    features = LoginFeatures(**usual | {"failed_now": failed, "ip_uses": ip_uses})
    assert failed_and_ip_score(features) == expected
