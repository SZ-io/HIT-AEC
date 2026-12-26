from collections import Counter, defaultdict
from datetime import datetime, timedelta
from ipaddress import ip_network
from itertools import pairwise

import pytest

from generator import generate, surprises
from generator.cities import CITIES
from generator.generate import START_DATE, create_logins
from generator.networks import PROVIDERS
from generator.normal_logins import local_time
from generator.travel import can_travel
from generator.users import create_users
from login_event import LoginEvent, LoginLabel

WEEKS = 24
SEEDS = range(1, 6)
KINDS = ["business_trip", "new_device", "late_work", "forgotten_password"]
PHONES = {"iPhone", "Android"}
COMPUTERS = {"MacBook", "Windows"}


def logins_with(steps, seed):
    """The history with only these extra steps. The attacks have their own tests."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(generate, "EXTRA_STEPS", steps)
        return create_logins(seed, WEEKS)


USERS = {seed: {user.user_id: user for user in create_users(seed)} for seed in SEEDS}
BEFORE = {seed: logins_with([], seed) for seed in SEEDS}
AFTER = {seed: logins_with([surprises.add_surprises], seed) for seed in SEEDS}

each_seed = pytest.mark.parametrize("seed", SEEDS)
each_kind = pytest.mark.parametrize("kind", KINDS)


def of_kind(seed, kind):
    return [login for login, label in AFTER[seed] if label.scenario == kind]


def by_user(pairs):
    result = defaultdict(list)
    for login, label in pairs:
        result[login.user_id].append((login, label))
    return result


def originals(seed):
    """The login before the step, for every ID."""
    return {login.login_id: login for login, _ in BEFORE[seed]}


def changed_fields(old, new):
    return {name for name in LoginEvent.model_fields if getattr(old, name) != getattr(new, name)}


def hours_after_usual(user, login):
    """How long after the user's usual hour the login is, on the closest day."""
    clock = login.timestamp.replace(tzinfo=None)
    midnight = datetime(clock.year, clock.month, clock.day)
    hours = [(clock - day).total_seconds() / 3600 - user.usual_hour for day in (midnight, midnight - timedelta(days=1))]
    return min(hours, key=abs)


def shift_day(user, login):
    """The date on which the usual hour closest to this login belongs."""
    start = login.timestamp.replace(tzinfo=None) - timedelta(hours=user.usual_hour + hours_after_usual(user, login))
    return (start + timedelta(minutes=1)).date()


# All surprises together


def test_same_seed_gives_same_result():
    assert logins_with([surprises.add_surprises], 1) == AFTER[1]


@each_seed
def test_about_6_percent_are_surprises(seed):
    counts = Counter(label.scenario for _, label in AFTER[seed])
    assert set(counts) == {"normal", "regular_trip", *KINDS}
    assert sum(counts[kind] for kind in KINDS) / len(AFTER[seed]) == pytest.approx(0.06, abs=0.005)
    for kind in KINDS:
        percent = 100 * counts[kind] / len(AFTER[seed])
        assert percent == pytest.approx(surprises.SURPRISE_PERCENT[kind], abs=0.4)


def test_amounts_can_be_changed(monkeypatch):
    monkeypatch.setattr(
        surprises, "SURPRISE_PERCENT", {"business_trip": 0, "new_device": 0, "late_work": 3, "forgotten_password": 0}
    )
    pairs = logins_with([surprises.add_surprises], 1)
    counts = Counter(label.scenario for _, label in pairs)
    assert set(counts) == {"normal", "regular_trip", "late_work"}
    assert counts["late_work"] / len(pairs) == pytest.approx(0.03, abs=0.002)


@each_seed
@each_kind
def test_every_part_of_the_period_has_every_kind(seed, kind):
    start = local_time(START_DATE, 0, "Tel Aviv")
    shares = [(login.timestamp - start) / timedelta(weeks=WEEKS) for login in of_kind(seed, kind)]
    assert any(share < 0.6 for share in shares)
    assert any(0.6 <= share < 0.8 for share in shares)
    assert any(share >= 0.8 for share in shares)


@each_seed
@each_kind
def test_surprises_are_spread_across_users(seed, kind):
    users = Counter(login.user_id for login in of_kind(seed, kind))
    assert len(users) >= 8
    assert max(users.values()) <= 0.25 * users.total()


@each_seed
def test_no_logins_are_added_or_removed(seed):
    after = Counter((login.login_id, login.user_id) for login, _ in AFTER[seed])
    assert after == Counter((login.login_id, login.user_id) for login, _ in BEFORE[seed])


@each_seed
def test_history_is_in_time_order_and_possible(seed):
    assert all(a.timestamp <= b.timestamp for (a, _), (b, _) in pairwise(AFTER[seed]))
    for pairs in by_user(AFTER[seed]).values():
        for (first, _), (second, _) in pairwise(pairs):
            assert can_travel(first.city, first.timestamp, second.city, second.timestamp)


@each_seed
def test_every_login_is_valid(seed):
    for login, _ in AFTER[seed]:
        assert LoginEvent.model_validate_json(login.model_dump_json()) == login
        provider = PROVIDERS[login.isp]
        assert login.ip_address in ip_network(provider.ip_range)
        assert login.country == provider.country == CITIES[login.city].country
        # The time zone is the one of the city.
        clock = login.timestamp.replace(tzinfo=None)
        hours = (clock - datetime(clock.year, clock.month, clock.day)).total_seconds() / 3600
        assert local_time(clock.date(), hours, login.city).isoformat() == login.timestamp.isoformat()


@each_seed
def test_labels_are_not_attacks_and_stay_out_of_the_login(seed):
    label_fields = set(LoginLabel.model_fields) - {"login_id"}
    for login, label in AFTER[seed]:
        assert label.login_id == login.login_id
        assert not label.is_attack and label.attack_type is None
        assert not label_fields & set(login.model_dump())
        assert not any(kind in login.model_dump_json() for kind in KINDS)


@each_seed
def test_other_logins_stay_unchanged(seed):
    """Only a new device also changes later logins of that user, and only their device and browser."""
    old_logins = originals(seed)
    old_scenarios = {label.login_id: label.scenario for _, label in BEFORE[seed]}
    replacements = replaced_devices(seed)
    for login, label in AFTER[seed]:
        old = old_logins[login.login_id]
        if label.scenario not in KINDS:
            assert label.scenario == old_scenarios[login.login_id]
            assert changed_fields(old, login) <= {"device", "browser"}
        else:
            assert old_scenarios[login.login_id] == "normal"
        if changed_fields(old, login) & {"device", "browser"}:
            assert (login.user_id, old.device, login.device) in replacements


# Business trips


@each_seed
def test_business_trips(seed):
    users, old_logins = USERS[seed], originals(seed)
    trips = defaultdict(list)
    for login in of_kind(seed, "business_trip"):
        trips[login.user_id, login.ip_address].append(login)
    ips_in_israel = {login.ip_address for login, _ in AFTER[seed] if login.country == "IL"}
    for (user_id, ip), logins in trips.items():
        user = users[user_id]
        assert user_id != "user_06"
        assert logins[0].country != "IL"
        assert len({(login.city, login.isp) for login in logins}) == 1
        assert ip not in ips_in_israel
        days = {shift_day(user, login) for login in logins}
        assert len(days) >= 2
        assert (max(days) - min(days)).days + 1 <= 5
        # Every login of the user on those days is part of the trip.
        same_days = [
            login for login, _ in by_user(AFTER[seed])[user_id] if min(days) <= shift_day(user, login) <= max(days)
        ]
        assert same_days == logins
        for login in logins:
            # Local time: the clock shows the usual hours of the user.
            old = old_logins[login.login_id]
            assert login.timestamp.replace(tzinfo=None) == old.timestamp.replace(tzinfo=None)
            allowed = {"timestamp", "city", "country", "isp", "ip_address", "device", "browser"}
            assert changed_fields(old, login) <= allowed
    # A hotel IP belongs to one trip.
    assert len({ip for _, ip in trips}) == len(trips)


def test_trips_go_to_every_city_abroad():
    cities = {login.city for seed in SEEDS for login in of_kind(seed, "business_trip")}
    assert cities == {name for name, city in CITIES.items() if city.country != "IL"}


# New devices


def replaced_devices(seed):
    """{(user_id, old device, new device)} according to the logins labelled new_device."""
    old_logins = originals(seed)
    return {(login.user_id, old_logins[login.login_id].device, login.device) for login in of_kind(seed, "new_device")}


@each_seed
def test_new_devices(seed):
    old_logins = originals(seed)
    replacements = replaced_devices(seed)
    assert replacements
    for user_id, old, new in replacements:
        assert {old, new} in (PHONES, COMPUTERS)
        pairs = by_user(AFTER[seed])[user_id]
        # The user never had this type before.
        assert new not in {device for devices in USERS[seed][user_id].devices.values() for device, _ in devices}
        with_new = [i for i, (login, _) in enumerate(pairs) if login.device == new]
        # Exactly the first 5 logins get the scenario.
        scenarios = [pairs[i][1].scenario for i in with_new]
        assert scenarios[:5] == ["new_device"] * 5
        assert "new_device" not in scenarios[5:]
        # From then on, the new device replaces the old one everywhere.
        assert old not in {login.device for login, _ in pairs[with_new[0] :]}
        assert all(old_logins[pairs[i][0].login_id].device == old for i in with_new)
    # Every login labelled new_device belongs to one of these replacements.
    assert len(of_kind(seed, "new_device")) == 5 * len(replacements)
    for login in of_kind(seed, "new_device"):
        assert changed_fields(old_logins[login.login_id], login) <= {"device", "browser"}


def test_phones_and_computers_are_both_replaced():
    new_devices = {login.device for seed in SEEDS for login in of_kind(seed, "new_device")}
    assert new_devices & PHONES and new_devices & COMPUTERS


def test_browser_exists_on_the_device():
    impossible = {("Android", "Safari"), ("Windows", "Safari"), ("MacBook", "Edge")}
    for seed in SEEDS:
        assert not impossible & {(login.device, login.browser) for login, _ in AFTER[seed]}


# Late work


@each_seed
def test_late_work(seed):
    old_logins = originals(seed)
    for login in of_kind(seed, "late_work"):
        user = USERS[seed][login.user_id]
        assert 3 - 0.001 <= hours_after_usual(user, login) <= 6 + 0.001
        # For users with a spread of 3 hours, this would be normal.
        assert user.hour_spread < 3
        assert changed_fields(old_logins[login.login_id], login) <= {"timestamp", "device", "browser"}
    assert not {"user_06", "user_07", "user_09", "user_14"} & {login.user_id for login in of_kind(seed, "late_work")}


# Forgotten passwords


@each_seed
def test_forgotten_password(seed):
    old_logins = originals(seed)
    for user_id, pairs in by_user(AFTER[seed]).items():
        user = USERS[seed][user_id]
        for i, (login, label) in enumerate(pairs):
            if label.scenario != "forgotten_password":
                continue
            assert 3 <= login.failed_attempts <= 6
            assert login.city in (user.home_city, user.work_city)
            earlier = [pair[0] for pair in pairs[:i]]
            assert login.ip_address in {e.ip_address for e in earlier}
            assert (login.device, login.browser) in {(e.device, e.browser) for e in earlier}
            allowed = {"failed_attempts", "device", "browser"}
            assert changed_fields(old_logins[login.login_id], login) <= allowed


def test_failed_attempts_cover_the_whole_range():
    attempts = {login.failed_attempts for seed in SEEDS for login in of_kind(seed, "forgotten_password")}
    assert attempts == {3, 4, 5, 6}
