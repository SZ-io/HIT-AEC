"""Creates the everyday logins of one user, including trips abroad. README.md explains the rules."""

from datetime import UTC, datetime, time, timedelta, timezone
from ipaddress import ip_address
from typing import NamedTuple
from uuid import UUID
from zoneinfo import ZoneInfo

from generator.cities import CITIES
from generator.habits import HABITS
from generator.networks import PROVIDERS
from generator.travel import can_travel
from generator.users import unused_ip
from login_event import LoginEvent, LoginLabel

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]  # the order of date.weekday()

MAX_SPREADS = 3  # how far from the usual hour a login can be
MAX_TRIES = 100  # how many times to draw the hours of a day again if the travel is impossible
PROVIDER_CHANGE_PERCENT = 20  # of the new IPs at home, when a change is allowed
DAYS_BETWEEN_PROVIDER_CHANGES = 30
WRONG_PASSWORD_COUNTS = {1: 75, 2: 20, 3: 5}  # shares, when there was at least one

CAFE_PROVIDERS = sorted({habits["providers"]["home"] for habits in HABITS.values()})


class Stop(NamedTuple):
    """When and where one login happens."""

    timestamp: datetime
    city: str
    place: str


class Trip(NamedTuple):
    city: str
    provider: str
    hotel_ip: str


def create_normal_logins(network, start_date, days):
    """Return the (login, label) pairs of the network's user, in time order.

    The network remembers the user's current IPs. Calling this again with the same network continues from there.
    """
    user, rng = network.user, network.rng
    trips = plan_trips(user, start_date, days, network.used_ips, rng)
    pairs = []
    previous = None
    for day in (start_date + timedelta(days=i) for i in range(days)):
        if WEEKDAYS[day.weekday()] not in user.usual_days:
            continue
        trip = trips.get(day)
        for stop in plan_day(user, day, trip, previous, rng):
            if trip:
                provider, ip = trip.provider, trip.hotel_ip
            else:
                provider, ip = network.connect(stop.place, day)
            device, browser = pick(user.devices[stop.place], rng)
            pairs.append(
                create_pair(
                    rng,
                    scenario="regular_trip" if trip else "normal",
                    user_id=user.user_id,
                    timestamp=stop.timestamp,
                    city=stop.city,
                    device=device,
                    browser=browser,
                    isp=provider,
                    ip=ip,
                    failed_attempts=wrong_passwords(user, rng),
                )
            )
            previous = stop
    return pairs


def create_pair(rng, scenario, attack_type=None, *, city, ip, **details):
    """One login and its label, with the same ID. Without an attack_type the login is not an attack."""
    login_id = UUID(int=rng.getrandbits(128), version=4)
    login = LoginEvent(
        login_id=login_id,
        city=city,
        country=CITIES[city].country,
        ip_address=ip_address(ip),
        **details,
    )
    label = LoginLabel(
        login_id=login_id,
        is_attack=attack_type is not None,
        attack_type=attack_type,
        scenario=scenario,
    )
    return login, label


def pick(shares, rng):
    """Pick one key. The values are the shares."""
    return rng.choices(list(shares), weights=list(shares.values()))[0]


def happens(percent, rng):
    return rng.random() * 100 < percent


def wrong_passwords(user, rng):
    return pick(WRONG_PASSWORD_COUNTS, rng) if happens(user.mistype_percent, rng) else 0


def local_time(day, hour, city):
    """The local time in the city, counted from the day's midnight. Hour 24.5 is 00:30 on the next date."""
    wall_time = datetime.combine(day, time()) + timedelta(seconds=round(hour * 3600))
    # Going through UTC moves a time that the clock change skips: 02:30 becomes 03:30.
    zone = ZoneInfo(CITIES[city].timezone)
    moment = wall_time.replace(tzinfo=zone).astimezone(UTC).astimezone(zone)
    # Keep only the offset, such as +03:00. Python ignores clock changes when it compares or
    # subtracts two times that share the same ZoneInfo.
    return moment.replace(tzinfo=timezone(moment.utcoffset()))


def draw_hour(user, rng):
    """Usually close to the usual hour, and never more than MAX_SPREADS spreads away."""
    while True:
        spreads = rng.gauss(0, 1)
        if abs(spreads) <= MAX_SPREADS:
            return user.usual_hour + spreads * user.hour_spread


def plan_day(user, day, trip, previous, rng):
    """Choose the places and times of one day's logins, so that the user can really get to all of them."""
    # The average is usually a whole number. An average of 2.5 gives 2 or 3.
    count = int(user.logins_per_day + rng.random()) + rng.choice([-1, 0, 0, 0, 1])
    places = []
    for _ in range(count):
        place = "home" if trip else pick(user.places, rng)
        if trip:
            city = trip.city
        elif place == "phone_network":
            city = rng.choice([user.home_city, user.work_city])
        else:
            city = user.home_city if place == "home" else user.work_city
        places.append((city, place))

    while places:
        for _ in range(MAX_TRIES):
            stops = sorted(Stop(local_time(day, draw_hour(user, rng), city), city, place) for city, place in places)
            if is_possible(stops, previous):
                return stops
        places.pop()  # too little time, for example after a long flight: one login fewer
    return []


def is_possible(stops, previous):
    route = [previous, *stops] if previous else stops
    return all(can_travel(a.city, a.timestamp, b.city, b.timestamp) for a, b in zip(route, route[1:]))


def plan_trips(user, start_date, days, used_ips, rng):
    """Return {date: Trip} for every day abroad.

    A 30-day month is split into equal parts with one trip in each. The first and last day of a
    part are always at home, so two trips never touch. A part that doesn't fit in the period is skipped.
    """
    trips = {}
    if not user.trips:
        return trips
    part = 30 // user.trips["trips_per_month"]
    for part_start in range(0, days - part + 1, part):
        length = rng.randint(user.trips["min_days"], user.trips["max_days"])
        first_day = part_start + rng.randint(1, part - length - 1)
        city = rng.choice(user.trips["cities"])
        provider = rng.choice([name for name, p in PROVIDERS.items() if p.country == CITIES[city].country])
        trip = Trip(city, provider, unused_ip(provider, used_ips, rng))
        for i in range(first_day, first_day + length):
            trips[start_date + timedelta(days=i)] = trip
    return trips


class UserNetwork:
    """The user's current IP addresses in Israel. They change over time. rng is a random.Random."""

    def __init__(self, user, rng):
        self.user = user
        self.rng = rng
        self.known_ips = {place: list(ips) for place, ips in user.known_ips.items()}
        self.used_ips = {ip for ips in user.known_ips.values() for ip in ips}
        self.last_provider_change = None

    def connect(self, place, day):
        """Return the provider and IP address for one login."""
        provider = self.user.providers[place]
        known = self.known_ips[place]
        if not happens(self.user.new_ip_percent, self.rng):
            return provider, self.rng.choice(known)

        # The phone network gives a new address, which replaces one of the known ones.
        if place == "phone_network":
            ip = unused_ip(provider, self.used_ips, self.rng)
            known[self.rng.randrange(len(known))] = ip
            return provider, ip

        # The home provider changes the home IP, and the new one stays in use.
        if place == "home" and self.provider_can_change(day) and happens(PROVIDER_CHANGE_PERCENT, self.rng):
            ip = unused_ip(provider, self.used_ips, self.rng)
            known[0] = ip
            self.last_provider_change = day
            return provider, ip

        # Otherwise it is a cafe in the same city, and its IP is used once.
        provider = self.rng.choice(CAFE_PROVIDERS)
        return provider, unused_ip(provider, self.used_ips, self.rng)

    def provider_can_change(self, day):
        last = self.last_provider_change
        return last is None or (day - last).days >= DAYS_BETWEEN_PROVIDER_CHANGES
