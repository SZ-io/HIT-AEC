from datetime import datetime, timedelta
from ipaddress import ip_address
from math import isfinite
from uuid import uuid4

import pytest

from features import feature_report
from features.login_features import (
    FEATURE_NAMES,
    MAX_IP_AGE_DAYS,
    MAX_IP_USES,
    MAX_SPEED_KMH,
    NEUTRAL_VALUES,
    RECENT_LOGINS,
    FeatureCalculator,
    calculate_features,
)
from generator.generate import create_logins
from login_event import LoginEvent

START = datetime.fromisoformat("2026-03-01T09:00:00+02:00")  # a Sunday


def login(days=0, hours=0, **changes):
    """A login some time after the start. Without changes, all details are the usual ones."""
    details = {
        "login_id": uuid4(),
        "user_id": "user_01",
        "timestamp": START + timedelta(days=days, hours=hours),
        "city": "Tel Aviv",
        "country": "IL",
        "device": "MacBook",
        "browser": "Safari",
        "isp": "Bezeq",
        "ip_address": "79.176.10.25",
        "failed_attempts": 0,
    }
    details.update(changes)
    details["ip_address"] = ip_address(details["ip_address"])
    return LoginEvent(**details)


def features_after(history, new_login):
    return calculate_features([*history, new_login])[-1]


@pytest.fixture(scope="module")
def generated():
    return [event for event, _ in create_logins(seed=42, weeks=8)]


# A user who is fully trusted: 60 days with one login a day.
USUAL = [login(days=day) for day in range(60)]


def test_batch_equals_one_by_one(generated):
    calculator = FeatureCalculator()
    assert calculate_features(generated) == [calculator.process(event) for event in generated]


def test_continuing_a_history_equals_one_run(generated):
    calculator = FeatureCalculator()
    half = len(generated) // 2
    parts = calculate_features(generated[:half], calculator) + calculate_features(generated[half:], calculator)
    assert parts == calculate_features(generated)


def test_later_logins_never_change_earlier_features(generated):
    everything = calculate_features(generated)
    for end in (1, 50, 400):
        assert calculate_features(generated[:end]) == everything[:end]


def test_no_missing_or_infinite_values(generated):
    for row in calculate_features(generated):
        assert all(isinstance(value, float) and isfinite(value) for value in row)


def test_names_and_order_are_fixed():
    # The trained models depend on this order. If it changes, they must be trained again.
    assert FEATURE_NAMES == (
        "ip_uses", "ip_age_days", "device_share", "provider_share", "city_share", "combination_share",
        "hour_share", "weekday_share", "failed_now", "failed_24h", "failed_7d", "travel_speed_kmh",
    )  # fmt: skip


def test_user_name_and_login_id_change_nothing():
    renamed = [login(days=day, user_id="someone_else") for day in range(60)]
    assert calculate_features(renamed) == calculate_features(USUAL)


def test_users_do_not_affect_each_other():
    other = [login(days=day, user_id="user_02", device="iPad", city="Haifa") for day in range(60)]
    mixed = [event for pair in zip(USUAL, other) for event in pair]
    assert calculate_features(mixed)[::2] == calculate_features(USUAL)


def test_first_login_is_neutral():
    first = features_after([], login())
    for name, neutral in NEUTRAL_VALUES.items():
        assert getattr(first, name) == pytest.approx(neutral)
    assert (first.failed_24h, first.failed_7d, first.travel_speed_kmh) == (0, 0, 0)


def test_failed_attempts_count_in_full_at_the_first_login():
    assert features_after([], login(failed_attempts=9)).failed_now == 9


def test_trust_needs_enough_days_and_not_only_enough_logins():
    busy = [login(hours=hour) for hour in range(40)]
    assert features_after(busy, login(days=2, device="iPad")).device_share > 0.9
    assert features_after(USUAL, login(days=60, device="iPad")).device_share == 0


def test_new_and_known_ip():
    known = features_after(USUAL, login(days=60))
    new = features_after(USUAL, login(days=60, ip_address="5.28.1.1"))
    assert (known.ip_uses, known.ip_age_days) == (MAX_IP_USES, MAX_IP_AGE_DAYS)
    assert (new.ip_uses, new.ip_age_days) == (0, 0)


def test_ip_used_twice_three_days_ago():
    history = USUAL + [login(days=60, ip_address="5.28.1.1"), login(days=61, ip_address="5.28.1.1")]
    row = features_after(history, login(days=63, ip_address="5.28.1.1"))
    assert row.ip_uses == 2
    assert row.ip_age_days == pytest.approx(3)


def test_new_combination_of_known_details():
    # Two habits: the MacBook on Bezeq and the iPhone on Partner. Then the iPhone on Bezeq.
    history = [
        login(days=day, **({"device": "iPhone", "isp": "Partner"} if day % 2 else {})) for day in range(60)
    ]
    row = features_after(history, login(days=60, device="iPhone"))
    assert (row.device_share, row.provider_share, row.city_share) == (0.5, 0.5, 1)
    assert row.combination_share == 0


def test_a_known_device_with_a_new_browser_is_new():
    assert features_after(USUAL, login(days=60, browser="Chrome")).device_share == 0


def test_replaced_device_becomes_normal():
    long_history = [login(days=day) for day in range(300)]
    replaced = [login(days=300 + day, device="iPad") for day in range(RECENT_LOGINS + 1)]
    shares = [row.device_share for row in calculate_features(long_history + replaced)[300:]]
    assert shares[0] == 0
    assert shares[RECENT_LOGINS // 2] == 0.5
    assert shares[RECENT_LOGINS] == 1
    # The old device is forgotten too.
    assert features_after(long_history + replaced, login(days=500)).device_share == 0


def test_morning_and_evening_user():
    history = [login(days=day, hours=hours) for day in range(60) for hours in (-1, 11)]  # 08:00 and 20:00
    shares = {hour: features_after(history, login(days=60, hours=hour - 9)).hour_share for hour in (8, 14, 20)}
    assert shares == {8: 0.5, 14: 0, 20: 0.5}


def test_hours_around_midnight_are_close():
    history = [login(days=day, hours=14) for day in range(60)]  # 23:00
    assert features_after(history, login(days=60, hours=15)).hour_share == 1  # 00:00
    assert features_after(history, login(days=60, hours=16)).hour_share == 1  # 01:00, the edge of the window
    assert features_after(history, login(days=60, hours=17)).hour_share == 0  # 02:00


def test_weekday_share():
    sundays = [login(days=7 * week) for week in range(30)]
    assert features_after(sundays, login(days=210)).weekday_share == 1
    assert features_after(sundays, login(days=211)).weekday_share == 0


def test_failed_attempts_in_the_last_day_and_week():
    history = USUAL + [
        login(days=60, failed_attempts=1),
        login(days=65, failed_attempts=2),
        login(days=66, hours=12, failed_attempts=4),
    ]
    row = features_after(history, login(days=67, failed_attempts=8))
    # Exactly 7 days ago is already too old, and this login's own attempts are only in failed_now.
    assert (row.failed_now, row.failed_24h, row.failed_7d) == (8, 4, 6)


def test_failed_attempts_are_not_limited_to_the_recent_logins():
    history = [login(hours=hour / 10, failed_attempts=1) for hour in range(RECENT_LOGINS + 50)]
    assert features_after(history, login(hours=20)).failed_24h == RECENT_LOGINS + 50


def test_travel_speed():
    # Tel Aviv to Haifa is about 81 km in a straight line.
    haifa = {"city": "Haifa"}
    assert features_after(USUAL, login(days=59, hours=2, **haifa)).travel_speed_kmh == pytest.approx(40.6, abs=1)
    assert features_after(USUAL, login(days=59, hours=0.01, **haifa)).travel_speed_kmh == MAX_SPEED_KMH
    assert features_after(USUAL, login(days=59, **haifa)).travel_speed_kmh == MAX_SPEED_KMH  # same time
    assert features_after(USUAL, login(days=59, hours=2)).travel_speed_kmh == 0  # same city


def test_unknown_city_works():
    row = features_after(USUAL, login(days=60, city="Paris", country="FR"))
    assert (row.travel_speed_kmh, row.city_share) == (0, 0)


def test_travel_speed_uses_the_real_time_between_time_zones():
    # 09:00 in Tel Aviv, then 09:00 in London. That is 2 real hours, not 0.
    london = login(days=59, timestamp="2026-04-29T09:00:00+01:00", city="London", country="GB")
    history = [*USUAL[:59], login(timestamp="2026-04-29T09:00:00+03:00")]
    assert 0 < features_after(history, london.model_copy(update={"city": "Larnaca"})).travel_speed_kmh < 250
    assert features_after(history, london).travel_speed_kmh == MAX_SPEED_KMH


def test_hour_and_weekday_use_the_local_time():
    # Every login is on a Sunday at 23:00 local time. In UTC, New York's would be on Monday at 04:00.
    history = [login(days=7 * week, hours=14) for week in range(30)]
    new_york = login(timestamp="2026-11-29T23:00:00-05:00", city="New York", country="US")
    row = features_after(history, new_york)
    assert (row.hour_share, row.weekday_share) == (1, 1)


def test_same_moment_in_another_time_zone_is_in_order():
    # 08:30 in London is later than 09:00 in Tel Aviv, although the clock shows an earlier hour.
    calculate_features([login(), login(timestamp="2026-03-01T08:30:00+00:00")])


def test_logins_out_of_order_are_rejected():
    with pytest.raises(ValueError, match="time order"):
        calculate_features([login(days=1), login()])


def test_report_never_opens_the_test_part(monkeypatch, capsys):
    pairs = create_logins(seed=42, weeks=8)
    parts = {"train": pairs[: len(pairs) // 2], "validation": pairs[len(pairs) // 2 :]}  # no test part
    opened = []

    def load_part(name, with_labels):
        opened.append(name)
        return parts[name] if with_labels else [event for event, _ in parts[name]]

    monkeypatch.setattr(feature_report, "load_part", load_part)
    feature_report.main()
    assert opened == ["train", "validation"]
    printed = capsys.readouterr().out
    assert all(name in printed for name in FEATURE_NAMES)
    assert printed.count("What it shows:") == 3
