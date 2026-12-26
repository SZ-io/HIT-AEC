from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from generator import data_check, dataset
from generator.attacks import FinalState
from generator.clue_search import all_fields, make_table, meaningless_fields, search_clues
from generator.data_check import (
    COMBINED_RULE,
    SIMPLE_RULES,
    check_history,
    check_rules,
    conclusion,
    count_given_up,
    group_logins,
    is_too_easy,
)
from login_event import LoginEvent, LoginLabel

NEW_IP, NEW_DEVICE, NEW_PROVIDER, FAILED_ATTEMPTS, IMPOSSIBLE_TRAVEL = SIMPLE_RULES
START = datetime.fromisoformat("2026-05-12T09:00:00+03:00")


def login(hours=0, **changes):
    """A login some hours after the start. Without changes, all details are the usual ones."""
    details = {
        "login_id": uuid4(),
        "user_id": "user_01",
        "timestamp": START + timedelta(hours=hours),
        "city": "Tel Aviv",
        "country": "IL",
        "device": "MacBook",
        "browser": "Chrome",
        "isp": "Bezeq",
        "ip_address": "79.176.0.1",
        "failed_attempts": 0,
    }
    return LoginEvent.model_validate_json(LoginEvent.model_construct(**details | changes).model_dump_json())


def alarms_for(new_login, earlier=None):
    """The names of the rules that raise an alarm."""
    alarms = check_rules(new_login, [login()] if earlier is None else earlier)
    return {rule for rule, alarm in alarms.items() if alarm}


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, set()),
        ({"ip_address": "79.176.0.2"}, {NEW_IP}),
        ({"device": "iPhone"}, {NEW_DEVICE}),
        ({"browser": "Firefox"}, {NEW_DEVICE}),  # a known device with a new browser is a new pair
        ({"isp": "HOT"}, {NEW_PROVIDER}),
        ({"failed_attempts": 3}, set()),
        ({"failed_attempts": 4}, {FAILED_ATTEMPTS}),
        ({"ip_address": "79.176.0.2", "isp": "HOT"}, {NEW_IP, NEW_PROVIDER, COMBINED_RULE}),
    ],
)
def test_each_rule(changes, expected):
    assert alarms_for(login(hours=24, **changes)) == expected


def test_impossible_travel():
    # Tel Aviv to London takes about 7.5 hours, with the airports.
    london = {"city": "London", "country": "GB"}
    assert alarms_for(login(hours=7, **london)) == {IMPOSSIBLE_TRAVEL}
    assert alarms_for(login(hours=8, **london)) == set()


def test_travel_is_checked_from_the_last_login():
    earlier = [login(), login(hours=10, city="London", country="GB")]
    assert alarms_for(login(hours=12), earlier) == {IMPOSSIBLE_TRAVEL}


def test_history_is_separate_for_each_user():
    first = login()
    same_user = login(hours=1)
    other_user = login(hours=2, user_id="user_02")
    alarms = check_history([first, same_user, other_user])
    assert not alarms[same_user.login_id][NEW_IP]
    assert alarms[other_user.login_id][NEW_IP]


def test_a_later_login_does_not_change_an_earlier_answer():
    first, second = login(), login(hours=1, ip_address="79.176.0.2")
    assert check_history([first, second])[second.login_id] == check_history([first, second, login(2)])[second.login_id]
    assert check_history([first, second])[second.login_id][NEW_IP]


def pair(scenario, attack_type=None, **changes):
    new_login = login(**changes)
    label = LoginLabel(
        login_id=new_login.login_id, is_attack=bool(attack_type), attack_type=attack_type, scenario=scenario
    )
    return new_login, label


def test_groups():
    groups = group_logins([pair("normal"), pair("regular_trip"), pair("late_work"), pair("mimic", "mimic")])
    sizes = {name: len(ids) for name, ids in groups.items() if ids}
    assert sizes == {"All attacks": 1, "mimic": 1, "All harmless": 3, "normal": 2, "late_work": 1}


@pytest.mark.parametrize(
    "caught, false_alarms, too_easy", [(81, 5, True), (80, 5, False), (81, 5.1, False), (100, 0, True)]
)
def test_too_easy_limits(caught, false_alarms, too_easy):
    assert is_too_easy(caught, false_alarms) == too_easy


def test_given_up_values_are_counted():
    used, attack = pair("normal"), pair("mimic", "mimic", hours=24)
    replaced = {"user_01": FinalState(ips=set(), replaced_devices={"MacBook"})}
    current = {"user_01": FinalState(ips={"79.176.0.1"}, replaced_devices=set())}
    assert count_given_up([used, attack], replaced)["mimic"] == (1, 1, 1, 1)
    assert count_given_up([used, attack], current)["All attacks"] == (1, 0, 0, 0)
    # A replaced device counts also with another browser.
    other_browser = pair("mimic", "mimic", hours=24, browser="Firefox", ip_address="79.176.0.2")
    assert count_given_up([used, other_browser], replaced)["mimic"] == (1, 0, 1, 1)


def test_an_old_dataset_gives_a_clear_message(monkeypatch):
    monkeypatch.setattr(data_check, "load_part", lambda part, with_labels: [pair("normal")])
    with pytest.raises(SystemExit) as stopped:
        data_check.main()
    assert "another version" in stopped.value.code
    assert "python -m generator.dataset" in stopped.value.code


def test_conclusion_when_the_data_is_not_too_easy():
    line = conclusion({("weak", "validation"): (20, 1), ("best", "test"): (51.54, 9.7)}, clues=[])
    assert line.startswith("RESULT: the data is NOT too easy.")
    assert '"best", catches only 51.5% of the attacks in test with 9.7% false alarms' in line
    assert "\n" not in line


def test_conclusion_when_the_data_is_too_easy():
    results = {("weak", "test"): (20, 1), ("strong", "test"): (90, 2)}
    line = conclusion(results, clues=[])
    assert line.startswith("RESULT: the data is TOO EASY, because")
    assert "strong" in line and "weak" not in line
    # An accidental clue is also a reason.
    assert "TOO EASY, because a clue." in conclusion({("weak", "test"): (20, 1)}, clues=["a clue"])


def test_missing_dataset_gives_a_clear_message(monkeypatch, tmp_path):
    monkeypatch.setattr(dataset, "DATA_FOLDER", tmp_path)
    with pytest.raises(SystemExit) as stopped:
        data_check.main()
    assert "There is no dataset" in stopped.value.code
    assert "python -m generator.dataset" in stopped.value.code


def test_position_is_a_share_of_the_file():
    fields, _ = make_table([pair("normal") for _ in range(5)], meaningless_fields)
    assert [f["position"] for f in fields] == [0, 0.25, 0.5, 0.75, 1]


@pytest.mark.parametrize("make_fields", [all_fields, meaningless_fields])
def test_a_planted_clue_is_found(make_fields):
    # Every third login is an attack, and all attacks are at second 7.
    def logins_with_clue():
        return [
            pair("mimic", "mimic", timestamp=START.replace(second=7)) if i % 3 == 0 else pair("normal", hours=i)
            for i in range(90)
        ]

    auc, used = search_clues(logins_with_clue(), logins_with_clue(), make_fields)
    assert auc > 0.99
    assert "second" in used
