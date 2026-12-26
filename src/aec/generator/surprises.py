"""Turns some normal logins into harmless surprises. README.md explains the rules.

The surprises look a little suspicious, but they are not attacks. No login is added or removed.
"""

from collections import deque
from datetime import datetime, time, timedelta
from ipaddress import ip_address

from generator.cities import CITIES
from generator.networks import PROVIDERS
from generator.normal_logins import local_time
from generator.travel import can_travel
from generator.users import unused_ip
from login_event import LoginEvent, LoginLabel

# How many of all logins become each kind of surprise. Change the amounts here.
SURPRISE_PERCENT = {
    "business_trip": 2,
    "new_device": 1,
    "late_work": 1.5,
    "forgotten_password": 1.5,
}
# The period is split into equal parts, and each part gets the same amount of every kind.
PARTS = 5

TRIP_DAYS = (2, 5)
NEW_DEVICE_LOGINS = 5  # after this many logins, the new device is normal
LATE_HOURS = (3, 6)
FORGOTTEN_PASSWORD_ATTEMPTS = (3, 6)

# For users with a spread of 3 hours or more, a login 3-6 hours late is already normal.
LATE_WORK_SPREAD_LIMIT = 3

CITIES_ABROAD = [name for name, city in CITIES.items() if city.country != "IL"]
DEVICE_KINDS = [["iPhone", "Android"], ["MacBook", "Windows"]]  # a phone replaces a phone, a computer a computer
# Browsers that don't exist on the new device. Any other browser stays the same.
BROWSER_CHANGES = {("Android", "Safari"): "Chrome", ("Windows", "Safari"): "Edge", ("MacBook", "Edge"): "Safari"}


class History:
    """One user and their (login, label) pairs, in time order."""

    def __init__(self, user, pairs):
        self.user = user
        self.pairs = pairs

    def is_normal(self, i):
        return self.pairs[i][1].scenario == "normal"

    def shift_day(self, i):
        """The day the shift started: today or yesterday, whichever puts the login closer to the usual hour."""
        login = self.pairs[i][0]
        today = login.timestamp.date()
        days = [today - timedelta(days=1), today]
        return min(days, key=lambda day: abs(hours_since_midnight(login, day) - self.user.usual_hour))

    def replace_if_possible(self, start, new_pairs):
        """Replace the pairs from position start on, if the user can still get to every login in time."""
        end = start + len(new_pairs)
        before, after = self.pairs[max(start - 1, 0) : start], self.pairs[end : end + 1]
        route = [login for login, _ in before + new_pairs + after]
        if not all(can_travel(a.city, a.timestamp, b.city, b.timestamp) for a, b in zip(route, route[1:])):
            return False
        self.pairs[start:end] = new_pairs
        return True


def add_surprises(users, pairs, rng):
    """Return the pairs after changing some of the normal logins into surprises."""
    histories = [History(user, [pair for pair in pairs if pair[0].user_id == user.user_id]) for user in users]
    used_ips = {str(login.ip_address) for login, _ in pairs}
    used_ips |= {ip for user in users for ips in user.known_ips.values() for ip in ips}

    # Each function adds one surprise to one user and returns how many logins it changed, or 0 if it wasn't
    # possible. It can start at the given positions: the user's logins in this part, in random order.
    # Trips come first because they need whole days of normal logins.
    kinds = {
        "business_trip": lambda history, positions: add_business_trip(history, positions, used_ips, rng),
        "new_device": lambda history, positions: add_new_device(history, positions, rng),
        "late_work": lambda history, positions: add_late_work(history, positions, rng),
        "forgotten_password": lambda history, positions: add_forgotten_password(history, positions, rng),
    }
    times = [login.timestamp for login, _ in pairs]
    start, part_length = min(times), (max(times) - min(times)) / PARTS
    for kind, add_one in kinds.items():
        goal_per_part = len(pairs) * SURPRISE_PERCENT[kind] / 100 / PARTS
        turns = deque(rng.sample(histories, len(histories)))  # the users take turns, in random order
        total = 0
        for part in range(PARTS):
            part_start = start + part * part_length
            part_end = part_start + part_length
            failed = 0  # users in a row that had no suitable login
            while total < goal_per_part * (part + 1) and failed < len(turns):
                history = turns[0]
                turns.rotate(-1)
                positions = [
                    i for i, (login, _) in enumerate(history.pairs) if part_start <= login.timestamp <= part_end
                ]
                added = add_one(history, rng.sample(positions, len(positions)))
                total += added
                failed = 0 if added else failed + 1
    return [pair for history in histories for pair in history.pairs]


def add_business_trip(history, positions, used_ips, rng):
    """Move all logins of 2-5 days in a row to one city abroad."""
    if history.user.trips:  # travels often, so a trip is not a surprise
        return 0
    for position in positions:
        first_day = history.shift_day(position)
        last_day = first_day + timedelta(days=rng.randint(*TRIP_DAYS) - 1)
        trip = [i for i in range(len(history.pairs)) if first_day <= history.shift_day(i) <= last_day]
        # The user must be seen at home before and after, and log in on at least 2 of the days.
        around = [trip[0] - 1, trip[-1] + 1]
        if around[0] < 0 or around[1] == len(history.pairs):
            continue
        if any(history.pairs[i][0].country != "IL" for i in around + trip):
            continue
        if len({history.shift_day(i) for i in trip}) < TRIP_DAYS[0]:
            continue

        city = rng.choice(CITIES_ABROAD)
        country = CITIES[city].country
        provider = rng.choice([name for name, p in PROVIDERS.items() if p.country == country])
        hotel_ip = ip_address(unused_ip(provider, used_ips, rng))
        new_pairs = []
        for i in trip:
            login = history.pairs[i][0]
            # The same time on the clock, but in the time zone of the city.
            day = login.timestamp.date()
            timestamp = local_time(day, hours_since_midnight(login, day), city)
            new_pairs.append(
                change(
                    history.pairs[i],
                    "business_trip",
                    timestamp=timestamp,
                    city=city,
                    country=country,
                    isp=provider,
                    ip_address=hotel_ip,
                )
            )
        if history.replace_if_possible(trip[0], new_pairs):
            return len(new_pairs)
    return 0


def add_new_device(history, positions, rng):
    """Replace a phone or computer with a new type, from one login until the end of the history."""
    known = {device for devices in history.user.devices.values() for device, _ in devices}
    known |= {login.device for login, _ in history.pairs}
    # (old, new) for every device that has a type the user never had.
    options = [(old, new) for kind in DEVICE_KINDS for old in kind for new in kind if old in known and new not in known]
    for old, new in rng.sample(options, len(options)):
        for position in positions:
            changed = [i for i in range(position, len(history.pairs)) if history.pairs[i][0].device == old]
            first_logins = changed[:NEW_DEVICE_LOGINS]
            if len(first_logins) < NEW_DEVICE_LOGINS:
                continue
            # The first logins must be normal ones, and in this part of the period.
            if not all(history.is_normal(i) and i in positions for i in first_logins):
                continue
            for i in changed:
                login, label = history.pairs[i]
                scenario = "new_device" if i in first_logins else label.scenario
                browser = BROWSER_CHANGES.get((new, login.browser), login.browser)
                history.pairs[i] = change(history.pairs[i], scenario, device=new, browser=browser)
            return len(first_logins)
    return 0


def add_late_work(history, positions, rng):
    """Move the last login of a day to 3-6 hours after the usual hour."""
    if history.user.hour_spread >= LATE_WORK_SPREAD_LIMIT:
        return 0
    for i in positions:
        day = history.shift_day(i)
        is_last = i + 1 == len(history.pairs) or history.shift_day(i + 1) != day
        if not history.is_normal(i) or not is_last:
            continue
        hour = history.user.usual_hour + rng.uniform(*LATE_HOURS)  # can be after midnight
        timestamp = local_time(day, hour, history.pairs[i][0].city)
        if history.replace_if_possible(i, [change(history.pairs[i], "late_work", timestamp=timestamp)]):
            return 1
    return 0


def add_forgotten_password(history, positions, rng):
    """Add 3-6 failed attempts to a login from an IP and a device that the user already used."""
    for i in positions:
        login = history.pairs[i][0]
        earlier = [pair[0] for pair in history.pairs[:i]]
        same_ip = any(e.ip_address == login.ip_address for e in earlier)
        same_device = any((e.device, e.browser) == (login.device, login.browser) for e in earlier)
        if history.is_normal(i) and same_ip and same_device:
            attempts = rng.randint(*FORGOTTEN_PASSWORD_ATTEMPTS)
            history.pairs[i] = change(history.pairs[i], "forgotten_password", failed_attempts=attempts)
            return 1
    return 0


def change(pair, scenario, **details):
    """A copy of the pair with a new scenario and new login details. The ID stays the same."""
    login, label = pair
    return LoginEvent(**(dict(login) | details)), LoginLabel(**(dict(label) | {"scenario": scenario}))


def hours_since_midnight(login, day):
    """The time on the clock, counted from the day's midnight. 24.5 is 00:30 on the next date."""
    return (login.timestamp.replace(tzinfo=None) - datetime.combine(day, time())).total_seconds() / 3600
