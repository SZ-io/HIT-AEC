"""Turns a login into numbers, by comparing it with the same user's earlier logins.

The training notebook and the detection service must both use this code, so that a login gets
the same numbers in training and live. README.md explains every feature.
"""

from collections import Counter, deque
from datetime import timedelta, timezone
from typing import NamedTuple

from generator.cities import CITIES
from generator.travel import distance_km

# The share features look only at this many of the user's last logins. So a new device or network
# becomes normal after a while, and one that was replaced is forgotten.
RECENT_LOGINS = 100

# A user is fully trusted after this many logins AND this many days. See mix_with_neutral.
FULL_TRUST_LOGINS = 20
FULL_TRUST_DAYS = 30

HOUR_WINDOW = 2  # hours before and after the login that count as "the same time of day"

MAX_IP_USES = 10
MAX_IP_AGE_DAYS = 30
MAX_SPEED_KMH = 1000  # a passenger plane flies at about 800-900

SECONDS_IN_HOUR = 3600
SECONDS_IN_DAY = 24 * SECONDS_IN_HOUR


class LoginFeatures(NamedTuple):
    """The features of one login. This order is fixed, and the trained models depend on it."""

    ip_uses: float
    ip_age_days: float
    device_share: float
    provider_share: float
    city_share: float
    combination_share: float
    hour_share: float
    weekday_share: float
    failed_now: float
    failed_24h: float
    failed_7d: float
    travel_speed_kmh: float


FEATURE_NAMES = LoginFeatures._fields

# What a new user gets: the values of an ordinary login, so that having no history isn't suspicious.
# Failed attempts and travel speed are not here, because they don't need a long history.
NEUTRAL_VALUES = {
    "ip_uses": MAX_IP_USES,
    "ip_age_days": MAX_IP_AGE_DAYS,
    "device_share": 1,
    "provider_share": 1,
    "city_share": 1,
    "combination_share": 1,
    "hour_share": 0.5,  # the typical (median) value in train is 0.53. Few users always log in at the same hours.
    "weekday_share": 1 / 7,  # all days are equally common
}


class UserHistory:
    """What we remember about one user."""

    def __init__(self, first_login):
        self.first_time = first_login.timestamp
        self.login_count = 0
        self.recent = deque(maxlen=RECENT_LOGINS)  # when it's full, the oldest login drops out
        self.ip_uses = Counter()
        self.ip_first_time = {}
        self.last_week = deque()  # for the failed attempts. It can hold more than RECENT_LOGINS.

    def add(self, login):
        self.login_count += 1
        self.recent.append(login)
        self.ip_uses[login.ip_address] += 1
        self.ip_first_time.setdefault(login.ip_address, login.timestamp)
        self.last_week.append(login)
        while time_between(self.last_week[0], login) >= timedelta(days=7):
            self.last_week.popleft()


class FeatureCalculator:
    """Calculates the features one login at a time, and remembers the history of every user."""

    def __init__(self):
        self.histories = {}

    def process(self, login):
        """Return the features of this login, and only then add it to the user's history."""
        history = self.histories.get(login.user_id)
        if history is None:
            history = UserHistory(login)
        elif time_between(history.recent[-1], login) < timedelta(0):
            raise ValueError(f"The logins of {login.user_id} must be in time order")
        features = calculate(login, history)
        history.add(login)
        self.histories[login.user_id] = history
        return features


def calculate_features(logins, calculator=None):
    """Return the features of many logins in time order, one LoginFeatures for each login.

    To continue an earlier history, pass the calculator that processed it.
    """
    calculator = calculator or FeatureCalculator()
    return [calculator.process(login) for login in logins]


def calculate(login, history):
    values = {
        "ip_uses": min(history.ip_uses[login.ip_address], MAX_IP_USES),
        "ip_age_days": min(days_since(history.ip_first_time.get(login.ip_address), login), MAX_IP_AGE_DAYS),
        "device_share": share(history, lambda e: same(e, login, "device", "browser")),
        "provider_share": share(history, lambda e: same(e, login, "isp")),
        "city_share": share(history, lambda e: same(e, login, "city", "country")),
        "combination_share": share(
            history, lambda e: same(e, login, "device", "browser", "isp", "city", "country")
        ),
        "hour_share": share(history, lambda e: hours_apart(e, login) <= HOUR_WINDOW),
        "weekday_share": share(history, lambda e: e.timestamp.weekday() == login.timestamp.weekday()),
    }
    trust = trust_in(history, login)
    values = {name: mix_with_neutral(value, NEUTRAL_VALUES[name], trust) for name, value in values.items()}
    return LoginFeatures(
        **values,
        failed_now=float(login.failed_attempts),
        failed_24h=failed_before(history, login, timedelta(hours=24)),
        failed_7d=failed_before(history, login, timedelta(days=7)),
        travel_speed_kmh=travel_speed(history, login),
    )


def trust_in(history, login):
    """How well we know the user: 0 at the first login, 1 after enough logins and enough days."""
    days = days_since(history.first_time, login)
    return min(history.login_count / FULL_TRUST_LOGINS, days / FULL_TRUST_DAYS, 1)


def mix_with_neutral(value, neutral, trust):
    """A new user gets the neutral value. It slowly turns into the real one as the trust grows."""
    return float(trust * value + (1 - trust) * neutral)


def share(history, matches):
    """The share of the user's recent logins that match, from 0 to 1."""
    if not history.recent:
        return 0.0
    return sum(matches(earlier) for earlier in history.recent) / len(history.recent)


def same(earlier, login, *fields):
    return all(getattr(earlier, field) == getattr(login, field) for field in fields)


def hours_apart(earlier, login):
    """The gap between two local times of day on a 24-hour circle, so 23:00 and 00:00 are 1 hour apart."""
    gap = abs(second_of_day(earlier) - second_of_day(login))
    return min(gap, SECONDS_IN_DAY - gap) / SECONDS_IN_HOUR


def second_of_day(login):
    time = login.timestamp  # local time in the login's city
    return time.hour * SECONDS_IN_HOUR + time.minute * 60 + time.second


def failed_before(history, login, period):
    """Failed attempts of the earlier logins in this period, without the ones of this login."""
    return float(sum(e.failed_attempts for e in history.last_week if time_between(e, login) < period))


def travel_speed(history, login):
    """The straight-line speed in km/h needed since the previous login.

    It is 0 for a first login, and for a city that is not in cities.py because we can't measure
    the distance. A new city still shows in city_share.
    """
    if not history.recent:
        return 0.0
    previous = history.recent[-1]
    if previous.city == login.city or previous.city not in CITIES or login.city not in CITIES:
        return 0.0
    hours = time_between(previous, login).total_seconds() / SECONDS_IN_HOUR
    if hours == 0:
        return float(MAX_SPEED_KMH)
    return float(min(distance_km(previous.city, login.city) / hours, MAX_SPEED_KMH))


def time_between(earlier, login):
    return real_time_between(earlier.timestamp, login.timestamp)


def days_since(time, login):
    """Days from this time until the login, or 0 if there is no such time."""
    if time is None:
        return 0.0
    return real_time_between(time, login.timestamp).total_seconds() / SECONDS_IN_DAY


def real_time_between(start, end):
    """The time that really passed. In UTC, so it's also right between time zones and clock changes."""
    return end.astimezone(timezone.utc) - start.astimezone(timezone.utc)
