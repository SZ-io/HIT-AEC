from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, datetime, timedelta
from ipaddress import ip_network
from itertools import pairwise
from random import Random

import pytest

from generator import generate
from generator.cities import CITIES
from generator.generate import START_DATE, create_logins
from generator.networks import PROVIDERS
from generator.normal_logins import MAX_SPREADS, WEEKDAYS, UserNetwork, create_normal_logins, create_pair, local_time
from generator.travel import can_travel, distance_km, travel_hours
from generator.users import create_users
from login_event import LoginEvent, LoginLabel

WEEKS = 24
DAYS = [START_DATE + timedelta(days=i) for i in range(WEEKS * 7)]
SEEDS = range(1, 6)  # rates are checked over several seeds, so luck doesn't decide

USERS = {seed: {user.user_id: user for user in create_users(seed)} for seed in SEEDS}

def only_normal_logins(seed):
    """The history without surprises and attacks, which have their own tests."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(generate, "EXTRA_STEPS", [])
        return create_logins(seed, WEEKS)


PAIRS = {seed: only_normal_logins(seed) for seed in SEEDS}
USER_IDS = list(USERS[1])
ALL_PAIRS = [pair for seed in SEEDS for pair in PAIRS[seed]]

each_user = pytest.mark.parametrize("user_id", USER_IDS)


def histories(user_id):
    """The user and their pairs, for every seed."""
    for seed in SEEDS:
        yield USERS[seed][user_id], [pair for pair in PAIRS[seed] if pair[0].user_id == user_id]


def shift_day(user, login):
    """The day the shift started: of the possible midnights, the one closest to the usual hour."""
    def distance(day):
        return abs((login.timestamp.replace(tzinfo=None) - midnight(day)).total_seconds() / 3600 - user.usual_hour)

    today = login.timestamp.date()
    return min((today - timedelta(days=1), today), key=distance)


def midnight(day):
    return datetime(day.year, day.month, day.day)


def new_ip_logins(user, pairs):
    """Logins in Israel from an IP the user never used before."""
    seen = {ip for ips in user.known_ips.values() for ip in ips}
    result = []
    for login, _ in pairs:
        if login.country == "IL" and str(login.ip_address) not in seen:
            result.append(login)
        seen.add(str(login.ip_address))
    return result


def test_same_seed_gives_same_logins():
    assert only_normal_logins(seed=1) == PAIRS[1]


def test_different_seed_gives_different_logins():
    assert not {login.login_id for login, _ in PAIRS[1]} & {login.login_id for login, _ in PAIRS[2]}


def test_number_of_weeks_is_a_setting():
    logins = [login for login, _ in create_logins(seed=1, weeks=2)]
    assert {login.user_id for login in logins} == set(USER_IDS)
    # A shift on the last day can end after midnight.
    assert max(login.timestamp.date() for login in logins) <= START_DATE + timedelta(days=14)


def test_logins_are_valid_and_hold_no_labels():
    label_fields = set(LoginLabel.model_fields) - {"login_id"}
    for login, label in ALL_PAIRS:
        assert LoginEvent.model_validate_json(login.model_dump_json()) == login
        assert not label_fields & set(login.model_dump())
        assert label.login_id == login.login_id
        assert not label.is_attack
        assert label.scenario == ("normal" if login.country == "IL" else "regular_trip")


def test_login_ids_are_unique():
    for pairs in PAIRS.values():
        assert len({login.login_id for login, _ in pairs}) == len(pairs)


@each_user
def test_time_order_and_possible_travel(user_id):
    for _, pairs in histories(user_id):
        for (first, _), (second, _) in pairwise(pairs):
            assert first.timestamp <= second.timestamp
            assert can_travel(first.city, first.timestamp, second.city, second.timestamp)


@each_user
def test_history_covers_the_whole_period(user_id):
    for user, pairs in histories(user_id):
        days = {shift_day(user, login) for login, _ in pairs}
        assert min(days) <= START_DATE + timedelta(days=7)
        assert max(days) >= DAYS[-1] - timedelta(days=7)


@each_user
def test_days_and_hours_follow_the_habits(user_id):
    for user, pairs in histories(user_id):
        for login, _ in pairs:
            day = shift_day(user, login)
            assert WEEKDAYS[day.weekday()] in user.usual_days
            hour = (login.timestamp.replace(tzinfo=None) - midnight(day)).total_seconds() / 3600
            # The clock change can move a login by one hour, only in the night it happens.
            extra = 1 if day in (date(2026, 3, 26), date(2026, 3, 27)) else 0
            assert abs(hour - user.usual_hour) <= MAX_SPREADS * user.hour_spread + extra + 0.001


def test_rare_early_and_late_logins_happen():
    far = 0
    for user_id in USER_IDS:
        for user, pairs in histories(user_id):
            for login, _ in pairs:
                hours = login.timestamp.replace(tzinfo=None) - midnight(shift_day(user, login))
                far += abs(hours.total_seconds() / 3600 - user.usual_hour) > 2 * user.hour_spread
    # About 4.5% of a normal distribution is between 2 and 3 spreads away.
    assert 0.03 < far / len(ALL_PAIRS) < 0.07


@each_user
def test_logins_per_day_are_close_to_the_habit(user_id):
    for user, pairs in histories(user_id):
        usual_days = sum(WEEKDAYS[day.weekday()] in user.usual_days for day in DAYS)
        assert len(pairs) / usual_days == pytest.approx(user.logins_per_day, rel=0.15)
        # Not the same number every day.
        assert len(set(Counter(shift_day(user, login) for login, _ in pairs).values())) > 1


@each_user
def test_new_ip_and_mistype_rates_are_close_to_the_habit(user_id):
    new_ips = expected_new_ips = mistypes = expected_mistypes = 0
    for user, pairs in histories(user_id):
        new_ips += len(new_ip_logins(user, pairs))
        expected_new_ips += sum(login.country == "IL" for login, _ in pairs) * user.new_ip_percent / 100
        mistypes += sum(login.failed_attempts > 0 for login, _ in pairs)
        expected_mistypes += len(pairs) * user.mistype_percent / 100
    # The square root is about one standard deviation of a random count.
    assert abs(new_ips - expected_new_ips) < 3 * expected_new_ips**0.5
    assert abs(mistypes - expected_mistypes) < 3 * expected_mistypes**0.5


def test_places_and_devices_follow_the_habits():
    # User 02 has different providers and cities at home and at work, and few new IPs.
    for user, pairs in histories("user_02"):
        work = [login for login, _ in pairs if login.isp == "Bezeq" and login.city == user.work_city]
        assert len(work) / len(pairs) == pytest.approx(user.places["work"] / 100, abs=0.06)
        windows = [login for login in work if login.device == "Windows"]
        assert len(windows) / len(work) == pytest.approx(0.98, abs=0.04)


def only_at_home(seed):
    """A user who always logs in from home, always from a new IP. Every IP is a cafe or a provider change."""
    user = replace(
        USERS[1]["user_08"], places={"home": 100, "work": 0, "phone_network": 0}, new_ip_percent=50
    )
    network = UserNetwork(user, Random(seed))
    return [login for login, _ in create_normal_logins(network, START_DATE, WEEKS * 7)], user


@pytest.mark.parametrize("seed", SEEDS)
def test_home_ip_changes_at_most_once_a_month_and_stays_in_use(seed):
    logins, user = only_at_home(seed)
    counts = Counter(login.ip_address for login in logins)
    first_day = {}
    for login in logins:
        first_day.setdefault(login.ip_address, shift_day(user, login))
    # Cafe IPs are used once, so an IP that repeats is a home IP. The first one was already known.
    home_ips = [ip for ip, count in counts.items() if count > 1]
    assert 3 <= len(home_ips) <= 1 + len(DAYS) / 30 + 1
    changes = [first_day[ip] for ip in home_ips if str(ip) not in user.known_ips["home"]]
    assert all((second - first).days >= 30 for first, second in pairwise(changes))
    # After a change, the old home IP never comes back.
    order = [login.ip_address for login in logins if login.ip_address in home_ips]
    assert len([1 for first, second in pairwise(order) if first != second]) == len(home_ips) - 1


@each_user
def test_ip_belongs_to_the_provider(user_id):
    for _, pairs in histories(user_id):
        for login, _ in pairs:
            provider = PROVIDERS[login.isp]
            assert login.ip_address in ip_network(provider.ip_range)
            assert login.country == provider.country == CITIES[login.city].country


def test_night_shift_works_across_midnight():
    for user, pairs in histories("user_04"):
        after_midnight = [login for login, _ in pairs if login.timestamp.hour < 12]
        assert len(after_midnight) > 50
        # Wednesday's shift continues on Thursday, which is not a usual day.
        thursday = [login for login in after_midnight if WEEKDAYS[login.timestamp.weekday()] == "Thu"]
        assert thursday
        # Saturday is the first shift of the week, so there are no logins after midnight on Saturday.
        assert not [login for login in after_midnight if WEEKDAYS[login.timestamp.weekday()] == "Sat"]


def test_regular_trips():
    for user, pairs in histories("user_06"):
        trips = defaultdict(list)
        for login, _ in pairs:
            if login.country != "IL":
                trips[login.ip_address].append(login)
        assert len(trips) == len(DAYS) // 15
        for logins in trips.values():
            assert len({(login.city, login.isp) for login in logins}) == 1
            assert logins[0].city in user.trips["cities"]
            days = {shift_day(user, login) for login in logins}
            assert (max(days) - min(days)).days < user.trips["max_days"]
            assert {(login.device, login.browser) for login in logins} <= set(user.devices["home"])


def test_time_zones_and_clock_changes():
    def offset(day, city):
        return local_time(day, 12, city).isoformat()[-6:]

    assert offset(date(2026, 1, 4), "Tel Aviv") == "+02:00"
    assert offset(date(2026, 6, 1), "Tel Aviv") == "+03:00"
    assert offset(date(2026, 1, 4), "New York") == "-05:00"
    assert offset(date(2026, 6, 1), "New York") == "-04:00"
    assert offset(date(2026, 6, 1), "London") == "+01:00"
    # Israel skips 02:00-03:00 on 2026-03-27.
    assert local_time(date(2026, 3, 26), 26.5, "Tel Aviv").isoformat() == "2026-03-27T03:30:00+03:00"
    # Hour 24.5 is on the next date.
    assert local_time(date(2026, 5, 13), 24.5, "Haifa").isoformat() == "2026-05-14T00:30:00+03:00"


def test_logins_use_the_time_zone_of_the_city():
    for login, _ in ALL_PAIRS:
        wall_time = login.timestamp.replace(tzinfo=None)
        hours = (wall_time - midnight(wall_time.date())).total_seconds() / 3600
        assert local_time(wall_time.date(), hours, login.city) == login.timestamp


def test_travel_time():
    assert distance_km("Tel Aviv", "Jerusalem") == pytest.approx(54, abs=2)
    assert travel_hours("Tel Aviv", "Tel Aviv") == 0
    assert travel_hours("Tel Aviv", "Jerusalem") == pytest.approx(0.9, abs=0.05)
    # About 3,560 km: 4.5 hours in the air and 3 hours for the airports.
    assert travel_hours("Tel Aviv", "London") == pytest.approx(7.5, abs=0.1)
    leave = local_time(date(2026, 1, 5), 10, "Tel Aviv")
    assert not can_travel("Tel Aviv", leave, "London", local_time(date(2026, 1, 5), 15, "London"))  # 7 hours
    assert can_travel("Tel Aviv", leave, "London", local_time(date(2026, 1, 5), 16, "London"))  # 8 hours


def test_extra_steps_can_add_logins(monkeypatch):
    def add_attack(users, pairs, rng):
        details = pairs[0][0].model_dump(exclude={"login_id", "country", "ip_address"})
        return pairs + [create_pair(rng, "test", "test_attack", ip="79.176.10.25", **details)]

    monkeypatch.setattr(generate, "EXTRA_STEPS", [add_attack])
    pairs = create_logins(seed=1, weeks=WEEKS)
    attacks = [pair for pair in pairs if pair[1].is_attack]
    assert len(attacks) == 1
    # The normal logins stay the same.
    assert [pair for pair in pairs if not pair[1].is_attack] == PAIRS[1]
