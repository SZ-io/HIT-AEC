"""Adds attacks to the login history. README.md explains the rules.

The attacker has the user's real password, so every attack is an extra successful login.
The user's own logins stay unchanged.
"""

from collections import deque
from datetime import datetime, timedelta, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

from generator.cities import CITIES
from generator.networks import PROVIDERS
from generator.normal_logins import create_pair, draw_hour, happens, local_time
from generator.periods import period_end_times
from generator.surprises import History
from generator.travel import FLIGHT_SPEED_KMH, can_travel, distance_km
from generator.users import unused_ip

# How many attack logins of each type are in each period of periods.py. Change the amounts here.
ATTACK_COUNTS = {
    "impossible_travel": (8, 15, 40),  # first, because it needs two of the user's own logins in a row
    "password_guessing": (8, 15, 40),
    "mimic": (8, 15, 40),
    "known_network": (8, 15, 40),
    "slow_attack": (8, 15, 40),  # logins, not series. A period needs at least 3 for one series.
}
EASY_PERCENT = 50  # attacks that are easy to spot. The others are hard.
KNOWN_IP_PERCENT = 33  # for password_guessing, mimic and slow_attack. known_network always has a known IP.

MIN_EARLIER_LOGINS = 20  # before that, almost everything about a user is new
MAX_TRIES = 2000  # for each user, before it is the next user's turn. With 200, some users were often skipped.
MAX_UNUSUAL_DETAILS = {"mimic": 2, "slow_attack": 2}  # these two are quiet

ATTEMPTS_HARD = (4, 6)  # overlaps with forgotten_password on purpose
ATTEMPTS_EASY = (7, 12)

# impossible_travel: faster than this inside a country, or faster than a direct flight without airport time.
IMPOSSIBLE_ROAD_SPEED_KMH = 120
MIN_DISTANCE_KM = 30
TIME_SHARE_HARD = (0.6, 0.95)  # the share of the shortest possible time that the attacker "used"
TIME_SHARE_EASY = (0.1, 0.4)

SERIES_LOGINS = (3, 6)
SERIES_DAYS = 10

UNUSUAL_HOUR_GAP = 0.5  # an hour is unusual if no earlier login was within half an hour of it


class FinalState(NamedTuple):
    """What one user has at the end of the history. generate.py creates it."""

    ips: set  # the current IP addresses at home, at work and on the phone, as text
    replaced_devices: set  # the devices that the user replaced and doesn't have any more


class Target:
    """One user, with their own logins, their final state and the attacks on them so far."""

    def __init__(self, user, pairs, final_state):
        self.user = user
        self.final_state = final_state
        self.own = [login for login, _ in pairs]
        history = History(user, pairs)
        self.days = [history.shift_day(i) for i in range(len(pairs))]
        self.attacks = []

    def own_before(self, time):
        return [login for login in self.own if login.timestamp < time]


class Attacker:
    """Makes the random choices of the attacks, using only values that appear in normal logins."""

    def __init__(self, users, pairs, rng):
        logins = [login for login, _ in pairs]
        self.rng = rng
        self.cities = sorted({login.city for login in logins})
        self.providers = sorted({login.isp for login in logins})
        self.devices = sorted({(login.device, login.browser) for login in logins})
        self.used_ips = {str(login.ip_address) for login in logins}
        self.used_ips |= {ip for user in users for ips in user.known_ips.values() for ip in ips}

    def known_source(self, target, earlier):
        """An IP address the user already used at home, at work or on the phone, with its city and provider."""
        login = self.rng.choice(at_usual_cities(target.user, earlier))
        return {"city": login.city, "isp": login.isp, "ip": login.ip_address}

    def new_source(self, city, earlier, any_provider):
        """A new IP address in the city, from any provider there or from one the user already used there."""
        providers = [name for name in self.providers if PROVIDERS[name].country == CITIES[city].country]
        used = [name for name in providers if any((e.city, e.isp) == (city, name) for e in earlier)]
        provider = self.rng.choice(providers if any_provider or not used else used)
        return {"city": city, "isp": provider, "ip": unused_ip(provider, self.used_ips, self.rng)}

    def quiet_source(self, target, earlier, known_ip, easy):
        """An address in the user's home or work city."""
        if known_ip:
            return self.known_source(target, earlier)
        city = self.rng.choice(at_usual_cities(target.user, earlier)).city
        return self.new_source(city, earlier, any_provider=easy)

    def device(self, earlier, new):
        """A device and browser that the user already used, or a pair that is new for this user."""
        like = self.rng.choice(earlier)
        if not new:
            return {"device": like.device, "browser": like.browser}
        used = {(e.device, e.browser) for e in earlier}
        device, browser = self.rng.choice([pair for pair in self.devices if pair not in used])
        return {"device": device, "browser": browser}

    def odd_hour(self, user, easy):
        """An hour before or after the user's usual hours."""
        hours = self.rng.uniform(6, 12) if easy else self.rng.uniform(2.5, 4) * user.hour_spread
        return user.usual_hour + self.rng.choice([-1, 1]) * hours

    def few_failed_attempts(self):
        return int(happens(20, self.rng))


def add_attacks(users, pairs, rng, final_states):
    """Return the pairs with the attacks added. final_states is {user_id: FinalState}."""
    pairs = sorted(pairs, key=lambda pair: pair[0].timestamp)
    logins = [login for login, _ in pairs]
    end_times = period_end_times(logins)
    return pairs + create_attacks(users, pairs, rng, logins[0].timestamp, end_times, ATTACK_COUNTS, final_states)


def create_attacks(users, pairs, rng, first_start, end_times, attack_counts, final_states):
    """Return only the attacks. The pairs are the users' own logins, in time order.

    The first period starts at first_start, and each one ends at its time in end_times.
    attack_counts has the number of logins of each type in each period, like ATTACK_COUNTS.
    """
    targets = [
        Target(user, [pair for pair in pairs if pair[0].user_id == user.user_id], final_states[user.user_id])
        for user in users
    ]
    attacker = Attacker(users, pairs, rng)
    # No attack has the same time as another login. Otherwise their order would show which one was added.
    used_times = {login.timestamp for login, _ in pairs}

    attacks = []
    for attack_type, counts in attack_counts.items():
        turns = deque(rng.sample(targets, len(targets)))  # the users take turns, in random order
        start = first_start
        for end, count in zip(end_times, counts):
            for size in series_sizes(count, rng) if attack_type == "slow_attack" else [1] * count:
                easy = happens(EASY_PERCENT, rng)
                known_ip = happens(KNOWN_IP_PERCENT, rng)
                for _ in range(len(turns)):
                    target = turns[0]
                    turns.rotate(-1)
                    added = try_attack(attack_type, target, (start, end), size, known_ip, easy, attacker, used_times)
                    if added:
                        break
                target.attacks += [login for login, _ in added]
                used_times |= {login.timestamp for login, _ in added}
                attacks += added
            start = end
    return attacks


def series_sizes(count, rng):
    """Split the slow_attack logins of one period into series of 3-6 logins."""
    low, high = SERIES_LOGINS
    sizes = []
    while count >= low:
        # Never leave 1 or 2 logins, because they can't be a series.
        size = rng.choice([n for n in range(low, high + 1) if count - n == 0 or count - n >= low])
        sizes.append(size)
        count -= size
    return sizes


def try_attack(attack_type, target, period, size, known_ip, easy, attacker, used_times):
    """Return the new pairs of one attack on this user, or an empty list if there is no suitable place."""
    start, end = period
    # The attack happens on the same day as one of the user's own logins in this period.
    positions = [
        i for i, login in enumerate(target.own) if start <= login.timestamp < end and i >= MIN_EARLIER_LOGINS
    ]
    for _ in range(MAX_TRIES if positions else 0):
        position = attacker.rng.choice(positions)
        plans = PLANS[attack_type](target, position, size, known_ip, easy, attacker)
        new_pairs = []
        for plan in plans:
            pair = create_pair(
                attacker.rng, scenario=attack_type, attack_type=attack_type, user_id=target.user.user_id, **plan
            )
            login = pair[0]
            others = target.own + target.attacks + [added for added, _ in new_pairs]
            if not start <= login.timestamp < end or login.timestamp in used_times:
                break
            if given_up_details(login, target.own, target.final_state):
                break
            if not fits(login, others, target, attack_type):
                break
            unusual = unusual_details(login, target.own_before(login.timestamp))
            if not 1 <= len(unusual) <= MAX_UNUSUAL_DETAILS.get(attack_type, len(unusual)):
                break
            new_pairs.append(pair)
        if len(new_pairs) == size:
            return new_pairs
    return []


# Each function plans one try and returns the details of its logins.


def plan_password_guessing(target, position, size, known_ip, easy, attacker):
    earlier = before_the_day(target, position)
    if known_ip or not easy:
        source = attacker.quiet_source(target, earlier, known_ip, easy)
    else:
        source = attacker.new_source(attacker.rng.choice(attacker.cities), earlier, any_provider=True)
    odd = easy and happens(50, attacker.rng)
    hour = attacker.odd_hour(target.user, easy) if odd else draw_hour(target.user, attacker.rng)
    return [
        source
        | attacker.device(earlier, new=easy and happens(50, attacker.rng))
        | {
            "timestamp": local_time(target.days[position], hour, source["city"]),
            "failed_attempts": attacker.rng.randint(*(ATTEMPTS_EASY if easy else ATTEMPTS_HARD)),
        }
    ]


def plan_mimic(target, position, size, known_ip, easy, attacker):
    earlier = before_the_day(target, position)
    source = attacker.quiet_source(target, earlier, known_ip, easy)
    hour = draw_hour(target.user, attacker.rng)
    return [
        source
        | attacker.device(earlier, new=False)
        | {
            "timestamp": local_time(target.days[position], hour, source["city"]),
            "failed_attempts": attacker.few_failed_attempts(),
        }
    ]


def plan_known_network(target, position, size, known_ip, easy, attacker):
    """An easy one has both a new device and an odd hour. A hard one has only one of them."""
    earlier = before_the_day(target, position)
    source = attacker.known_source(target, earlier)
    new_device = easy or happens(50, attacker.rng)
    odd = easy or not new_device
    hour = attacker.odd_hour(target.user, easy) if odd else draw_hour(target.user, attacker.rng)
    return [
        source
        | attacker.device(earlier, new=new_device)
        | {
            "timestamp": local_time(target.days[position], hour, source["city"]),
            "failed_attempts": attacker.few_failed_attempts(),
        }
    ]


def plan_impossible_travel(target, position, size, known_ip, easy, attacker):
    """A login soon after one of the user's own, from a city that is too far away."""
    previous = target.own[position]
    earlier = target.own[: position + 1]
    city = attacker.rng.choice([c for c in attacker.cities if distance_km(previous.city, c) >= MIN_DISTANCE_KM])
    share = attacker.rng.uniform(*(TIME_SHARE_EASY if easy else TIME_SHARE_HARD))
    seconds = round(shortest_hours(previous.city, city) * share * 3600)
    moment = (previous.timestamp + timedelta(seconds=seconds)).astimezone(ZoneInfo(CITIES[city].timezone))
    return [
        attacker.new_source(city, earlier, any_provider=easy)
        | attacker.device(earlier, new=easy and happens(50, attacker.rng))
        | {
            "timestamp": moment.replace(tzinfo=timezone(moment.utcoffset())),  # a fixed offset, as in local_time
            "failed_attempts": attacker.few_failed_attempts(),
        }
    ]


def plan_slow_attack(target, position, size, known_ip, easy, attacker):
    """Several logins of one attacker, with the same address and device, on different days."""
    earlier = before_the_day(target, position)
    first_day = target.days[position]
    days = sorted({day for day in target.days if first_day <= day < first_day + timedelta(days=SERIES_DAYS)})
    if len(days) < size:
        return []
    source = attacker.quiet_source(target, earlier, known_ip, easy=False)
    who = source | attacker.device(earlier, new=easy)
    return [
        who
        | {
            "timestamp": local_time(day, draw_hour(target.user, attacker.rng), source["city"]),
            "failed_attempts": attacker.rng.randint(1, 3),
        }
        for day in sorted(attacker.rng.sample(days, size))
    ]


PLANS = {
    "password_guessing": plan_password_guessing,
    "mimic": plan_mimic,
    "known_network": plan_known_network,
    "impossible_travel": plan_impossible_travel,
    "slow_attack": plan_slow_attack,
}


def before_the_day(target, position):
    """The user's own logins until a day before this one, so that they are earlier than any hour we choose."""
    return target.own_before(target.own[position].timestamp - timedelta(days=1))


def at_usual_cities(user, logins):
    return [login for login in logins if login.city in (user.home_city, user.work_city)]


def shortest_hours(city_a, city_b):
    """A login sooner than this is clearly impossible, even without traffic or airport time."""
    same_country = CITIES[city_a].country == CITIES[city_b].country
    return distance_km(city_a, city_b) / (IMPOSSIBLE_ROAD_SPEED_KMH if same_country else FLIGHT_SPEED_KMH)


def fits(login, others, target, attack_type):
    """Is the travel from the login before and to the login after as it should be?"""
    before = max((o for o in others if o.timestamp < login.timestamp), key=lambda o: o.timestamp)
    after = min((o for o in others if o.timestamp > login.timestamp), key=lambda o: o.timestamp, default=None)
    if after and not can_travel(login.city, login.timestamp, after.city, after.timestamp):
        return False
    if attack_type != "impossible_travel":
        return can_travel(before.city, before.timestamp, login.city, login.timestamp)
    # Both neighbours are the user's own logins, and only the way to the attack is impossible.
    if before in target.attacks or after in target.attacks:
        return False
    hours = (login.timestamp - before.timestamp).total_seconds() / 3600
    return hours < shortest_hours(before.city, login.city)


def given_up_details(login, own, final_state):
    """The details that the user had before this login, but had already given up: "ip", "device".

    The device is compared without the browser: a replaced iPhone is given up with any browser.
    The user still has a detail if they use it again later, or have it at the end of the history. The end
    matters because an IP address that is still in use may just not have another login before the history ends.
    """
    ip, device = login.ip_address, login.device
    earlier = [e for e in own if e.timestamp < login.timestamp]
    later = [e for e in own if e.timestamp > login.timestamp]
    given_up = []
    if any(e.ip_address == ip for e in earlier) and not any(e.ip_address == ip for e in later):
        if str(ip) not in final_state.ips:
            given_up.append("ip")
    if any(e.device == device for e in earlier) and not any(e.device == device for e in later):
        if device in final_state.replaced_devices:
            given_up.append("device")
    return given_up


def unusual_details(login, earlier):
    """The names of the details that the user's own earlier logins never had."""
    unusual = []
    if login.ip_address not in {e.ip_address for e in earlier}:
        unusual.append("ip")
    if (login.device, login.browser) not in {(e.device, e.browser) for e in earlier}:
        unusual.append("device_and_browser")
    if login.isp not in {e.isp for e in earlier}:
        unusual.append("provider")
    if login.city not in {e.city for e in earlier}:
        unusual.append("city")
    if all(clock_gap(login, e) > UNUSUAL_HOUR_GAP for e in earlier):
        unusual.append("hour")
    if login.failed_attempts > max((e.failed_attempts for e in earlier), default=0):
        unusual.append("failed_attempts")
    # The address and the device are both known, but were never used together.
    if "ip" not in unusual and "device_and_browser" not in unusual:
        together = {(e.ip_address, e.device, e.browser) for e in earlier}
        if (login.ip_address, login.device, login.browser) not in together:
            unusual.append("combination")
    return unusual


def clock_gap(login, other):
    """Hours between two times on the clock, on any date. 23:30 and 00:30 are 1 hour apart."""
    gap = abs(clock_hour(login.timestamp) - clock_hour(other.timestamp))
    return min(gap, 24 - gap)


def clock_hour(timestamp: datetime):
    return timestamp.hour + timestamp.minute / 60 + timestamp.second / 3600
