from collections import Counter, defaultdict
from datetime import datetime, timedelta
from ipaddress import ip_network
from itertools import pairwise
from random import Random

import pytest

from generator import attacks, generate, stream
from generator.attacks import add_attacks
from generator.cities import CITIES
from generator.generate import create_history, create_logins
from generator.networks import PROVIDERS
from generator.normal_logins import local_time
from generator.surprises import add_surprises
from generator.travel import can_travel, distance_km
from generator.users import create_users
from login_event import LoginEvent, LoginLabel

WEEKS = 24
SEEDS = range(1, 6)
TYPES = ["password_guessing", "mimic", "known_network", "impossible_travel", "slow_attack"]


def without_attacks(seed):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(generate, "EXTRA_STEPS", [add_surprises])
        return create_logins(seed, WEEKS)


USERS = {seed: {user.user_id: user for user in create_users(seed)} for seed in SEEDS}
BEFORE = {seed: without_attacks(seed) for seed in SEEDS}
HISTORIES = {seed: create_history(seed, WEEKS) for seed in SEEDS}
AFTER = {seed: history for seed, (history, _, _) in HISTORIES.items()}

each_seed = pytest.mark.parametrize("seed", SEEDS)
each_type = pytest.mark.parametrize("attack_type", TYPES)


def of_type(seed, attack_type):
    return [login for login, label in AFTER[seed] if label.attack_type == attack_type]


def all_attacks(seed):
    return [login for login, label in AFTER[seed] if label.is_attack]


def by_user(pairs):
    result = defaultdict(list)
    for login, label in pairs:
        result[login.user_id].append((login, label))
    return result


def own_earlier(seed, attack):
    """The user's own logins before the attack."""
    return [
        login for login, _ in BEFORE[seed] if login.user_id == attack.user_id and login.timestamp < attack.timestamp
    ]


def steps(seed):
    """Every two logins in a row of the same user: (login, attack type or None) twice."""
    for pairs in by_user(AFTER[seed]).values():
        for (first, first_label), (second, second_label) in pairwise(pairs):
            yield first, first_label.attack_type, second, second_label.attack_type


def period(seed, login):
    first, last = BEFORE[seed][0][0].timestamp, BEFORE[seed][-1][0].timestamp
    share = (login.timestamp - first) / (last - first)
    return 0 if share < 0.6 else 1 if share < 0.8 else 2


def minutes(login):
    return login.timestamp.hour * 60 + login.timestamp.minute + login.timestamp.second / 60


def unusual(login, earlier):
    """What the user's own earlier logins never had. Written separately from the code in attacks.py."""
    gaps = [abs(minutes(login) - minutes(e)) for e in earlier]
    known_device = any((e.device, e.browser) == (login.device, login.browser) for e in earlier)
    known_ip = any(e.ip_address == login.ip_address for e in earlier)
    same_mix = any(
        (e.ip_address, e.device, e.browser) == (login.ip_address, login.device, login.browser) for e in earlier
    )
    checks = {
        "ip": not known_ip,
        "device_and_browser": not known_device,
        "provider": all(e.isp != login.isp for e in earlier),
        "city": all(e.city != login.city for e in earlier),
        "hour": all(min(gap, 24 * 60 - gap) > 30 for gap in gaps),
        "failed_attempts": all(e.failed_attempts < login.failed_attempts for e in earlier) and login.failed_attempts > 0,
        "combination": known_ip and known_device and not same_mix,
    }
    return {name for name, is_unusual in checks.items() if is_unusual}


def shortest_hours(city_a, city_b):
    """120 km/h inside a country, or a flight at 800 km/h without airport time."""
    return distance_km(city_a, city_b) / (120 if CITIES[city_a].country == CITIES[city_b].country else 800)


# All attacks together


def test_same_seed_gives_same_result():
    assert create_logins(1, WEEKS) == AFTER[1]


@each_seed
def test_own_logins_stay_unchanged(seed):
    assert [pair for pair in AFTER[seed] if not pair[1].is_attack] == BEFORE[seed]


@each_seed
@each_type
def test_amounts_in_each_period(seed, attack_type):
    counts = Counter(period(seed, login) for login in of_type(seed, attack_type))
    assert [counts[i] for i in range(3)] == [8, 15, 40]


def test_amounts_can_be_changed(monkeypatch):
    amounts = {"mimic": (1, 2, 3), "slow_attack": (0, 3, 7)}
    monkeypatch.setattr(attacks, "ATTACK_COUNTS", amounts)
    counts = Counter(label.attack_type for _, label in create_logins(1, WEEKS) if label.is_attack)
    assert counts == {"mimic": 6, "slow_attack": 10}


@each_seed
def test_attacks_are_spread_across_all_users(seed):
    users = Counter(login.user_id for login in all_attacks(seed))
    assert len(users) == 15
    assert max(users.values()) <= 0.1 * users.total()


@each_seed
@each_type
def test_each_type_is_spread_across_users(seed, attack_type):
    users = Counter(login.user_id for login in of_type(seed, attack_type))
    assert len(users) >= 12
    assert max(users.values()) <= 0.2 * users.total()


@each_seed
def test_labels(seed):
    for login, label in AFTER[seed]:
        assert label.login_id == login.login_id
        assert label.is_attack == (label.attack_type is not None)
        if label.is_attack:
            assert label.attack_type in TYPES
            assert label.scenario == label.attack_type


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
def test_history_is_in_time_order(seed):
    assert all(a.timestamp <= b.timestamp for (a, _), (b, _) in pairwise(AFTER[seed]))


@each_seed
def test_nothing_reveals_an_attack(seed):
    label_fields = set(LoginLabel.model_fields) - {"login_id"}
    for login, _ in AFTER[seed]:
        assert not label_fields & set(login.model_dump())
        assert not any(attack_type in login.model_dump_json() for attack_type in TYPES)
        assert login.login_id.version == 4
        assert login.timestamp.microsecond == 0
    assert len({login.login_id for login, _ in AFTER[seed]}) == len(AFTER[seed])
    # With equal times, the order would show which login was added later.
    times = Counter(login.timestamp for login, _ in AFTER[seed])
    assert all(times[login.timestamp] == 1 for login in all_attacks(seed))


@each_seed
def test_no_value_exists_only_in_attacks(seed):
    normal = [login for login, _ in BEFORE[seed]]
    for field in ("city", "country", "isp", "device", "browser"):
        values = {getattr(login, field) for login in normal}
        assert {getattr(login, field) for login in all_attacks(seed)} <= values
    pairs = {(login.device, login.browser) for login in normal}
    assert {(login.device, login.browser) for login in all_attacks(seed)} <= pairs


@each_seed
def test_a_quarter_come_from_an_ip_the_user_has_used(seed):
    known = [a for a in all_attacks(seed) if a.ip_address in {e.ip_address for e in own_earlier(seed, a)}]
    assert len(known) >= 0.25 * len(all_attacks(seed))


def given_up(attack, own, last_ips, replaced):
    """Does it use something the user gave up? Written separately from the code in attacks.py."""
    results = []
    for value, get, has_at_end in [
        (str(attack.ip_address), lambda e: str(e.ip_address), str(attack.ip_address) in last_ips),
        (attack.device, lambda e: e.device, attack.device not in replaced),  # with any browser
    ]:
        times = [e.timestamp for e in own if get(e) == value]
        used_before = bool(times) and min(times) < attack.timestamp
        results.append(used_before and max(times) < attack.timestamp and not has_at_end)
    return any(results)


def assert_almost_none_given_up(pairs, own_pairs, networks, normal_pairs):
    """own_pairs are all the users' own logins, and normal_pairs are the same logins before the surprises."""
    old_device = {login.login_id: login.device for login, _ in normal_pairs}
    own, replaced = defaultdict(list), defaultdict(set)
    for login, _ in own_pairs:
        own[login.user_id].append(login)
        if login.device != old_device[login.login_id]:
            replaced[login.user_id].add(old_device[login.login_id])
    last_ips = {n.user.user_id: {ip for ips in n.known_ips.values() for ip in ips} for n in networks}
    found = [
        given_up(login, own[login.user_id], last_ips[login.user_id], replaced[login.user_id])
        for login, label in pairs
        if label.is_attack
    ]
    assert found
    assert sum(found) <= 0.01 * len(found)


@each_seed
def test_attacks_do_not_use_what_the_user_gave_up(seed):
    history, networks, normal_pairs = HISTORIES[seed]
    assert_almost_none_given_up(history, BEFORE[seed], networks, normal_pairs)


@each_seed
def test_live_attacks_do_not_use_what_the_user_gave_up(seed, monkeypatch):
    # Keeps what create_live_logins gives to final_states: the state at the end of the stream.
    calls = []

    def remember(*details):
        calls.append(details)
        return generate.final_states(*details)

    monkeypatch.setattr(stream, "final_states", remember)
    live = stream.create_live_logins(seed, WEEKS, include_attacks=True)
    [(networks, normal_pairs, own_pairs)] = calls
    assert_almost_none_given_up(live, own_pairs, networks, normal_pairs)


def test_given_up_details():
    first, _ = BEFORE[1][0]
    login = first.model_copy(update={"timestamp": first.timestamp + timedelta(days=2)})
    again = first.model_copy(update={"timestamp": first.timestamp + timedelta(days=4)})
    has_all = attacks.FinalState(ips={str(first.ip_address)}, replaced_devices=set())
    has_nothing = attacks.FinalState(ips=set(), replaced_devices={first.device})
    assert attacks.given_up_details(login, [first], has_nothing) == ["ip", "device"]
    assert attacks.given_up_details(login, [first], has_all) == []  # still has them at the end
    assert attacks.given_up_details(login, [first, again], has_nothing) == []  # uses them again later
    assert attacks.given_up_details(login, [again], has_nothing) == []  # never had them before
    # A replaced device is given up with any browser, and a device in use isn't, also with any browser.
    other_browser = login.model_copy(update={"browser": "another browser"})
    assert attacks.given_up_details(other_browser, [first], has_nothing) == ["ip", "device"]
    assert attacks.given_up_details(other_browser, [first], has_all) == []
    assert attacks.given_up_details(other_browser, [first, again], has_nothing) == []


def test_attacks_continue_until_the_last_day():
    """In each fifth of the test period, the share of the attacks is close to the share of the normal logins."""
    shares = {True: Counter(), False: Counter()}
    on_last_day = 0
    for seed in SEEDS:
        first, last = BEFORE[seed][0][0].timestamp, BEFORE[seed][-1][0].timestamp
        test_start = first + 0.8 * (last - first)
        for login, label in AFTER[seed]:
            if login.timestamp >= test_start:
                shares[label.is_attack][min(int(5 * (login.timestamp - test_start) / (last - test_start)), 4)] += 1
        on_last_day += sum(last - login.timestamp < timedelta(days=1) for login in all_attacks(seed))
    assert on_last_day >= 5  # in all the seeds together, because the last day has only a few logins
    for fifth in range(5):
        attack_share, normal_share = [shares[kind][fifth] / shares[kind].total() for kind in (True, False)]
        assert 0.7 < attack_share / normal_share < 1.3


@each_seed
def test_a_new_ip_never_belongs_to_another_user(seed):
    owners = defaultdict(set)
    for login, _ in AFTER[seed]:
        owners[login.ip_address].add(login.user_id)
    assert all(len(owners[attack.ip_address]) == 1 for attack in all_attacks(seed))


@each_seed
def test_every_attack_has_an_unusual_detail(seed):
    for attack in all_attacks(seed):
        earlier = own_earlier(seed, attack)
        assert len(earlier) >= 15
        expected = unusual(attack, earlier)
        assert expected
        assert set(attacks.unusual_details(attack, earlier)) == expected


@each_seed
@each_type
def test_each_type_has_easy_and_hard_attacks(seed, attack_type):
    counts = Counter(len(unusual(a, own_earlier(seed, a))) for a in of_type(seed, attack_type))
    assert len(counts) >= 2


# Travel


@each_seed
def test_all_travel_is_possible_except_to_impossible_travel(seed):
    """This also means that no own login of a user looks impossible because of an attack."""
    for first, _, second, second_type in steps(seed):
        possible = can_travel(first.city, first.timestamp, second.city, second.timestamp)
        assert possible == (second_type != "impossible_travel")


@each_seed
def test_impossible_travel_is_clearly_impossible(seed):
    shares = []
    for first, first_type, second, second_type in steps(seed):
        if second_type == "impossible_travel":
            assert first_type is None  # the user's own login
            hours = (second.timestamp - first.timestamp).total_seconds() / 3600
            shares.append(hours / shortest_hours(first.city, second.city))
    assert len(shares) == 63
    assert max(shares) < 1
    # Some are close to the limit and some are far beyond it.
    assert sum(share > 0.6 for share in shares) >= 10
    assert sum(share < 0.4 for share in shares) >= 10


def test_impossible_travel_inside_israel_and_abroad():
    countries = {login.country for seed in SEEDS for login in of_type(seed, "impossible_travel")}
    assert countries == {"IL", "GB", "DE", "US", "GR", "CY"}


# The other types


@each_seed
def test_password_guessing(seed):
    attempts = [login.failed_attempts for login in of_type(seed, "password_guessing")]
    assert all(4 <= n <= 12 for n in attempts)
    # Some overlap with forgotten_password, and some don't.
    assert sum(n <= 6 for n in attempts) >= 10
    assert sum(n > 6 for n in attempts) >= 10


@each_seed
def test_mimic(seed):
    for login in of_type(seed, "mimic"):
        user, earlier = USERS[seed][login.user_id], own_earlier(seed, login)
        assert login.city in (user.home_city, user.work_city)
        assert (login.device, login.browser) in {(e.device, e.browser) for e in earlier}
        gap = abs(minutes(login) / 60 - user.usual_hour % 24)
        assert min(gap, 24 - gap) <= 3 * user.hour_spread + 0.001
        assert login.failed_attempts <= 1
        assert len(unusual(login, earlier)) <= 2


@each_seed
def test_known_network(seed):
    for login in of_type(seed, "known_network"):
        earlier = own_earlier(seed, login)
        same_ip = [e for e in earlier if e.ip_address == login.ip_address]
        assert same_ip
        assert login.isp == same_ip[0].isp
        assert login.city in {e.city for e in same_ip}
        assert unusual(login, earlier) & {"device_and_browser", "hour", "combination"}


@each_seed
def test_slow_attack(seed):
    series = defaultdict(list)
    for login in of_type(seed, "slow_attack"):
        assert 1 <= login.failed_attempts <= 3
        assert len(unusual(login, own_earlier(seed, login))) <= 2
        attacker = (login.user_id, period(seed, login), login.ip_address, login.device, login.browser)
        series[attacker].append(login)
    for logins in series.values():
        assert 3 <= len(logins) <= 6
        assert len({(login.city, login.isp) for login in logins}) == 1
        length = logins[-1].timestamp - logins[0].timestamp
        assert timedelta(days=1) < length < timedelta(days=11)


def test_series_sizes_add_up():
    for count in range(3, 60):
        sizes = attacks.series_sizes(count, Random(count))
        assert sum(sizes) == count
        assert all(3 <= size <= 6 for size in sizes)


def test_attacks_are_the_last_step():
    assert generate.EXTRA_STEPS[-1] is add_attacks
