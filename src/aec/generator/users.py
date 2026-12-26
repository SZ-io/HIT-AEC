"""Creates the simulated users: the habits from habits.py plus small changes that depend on the seed."""

from dataclasses import dataclass
from random import Random

from generator.habits import HABITS, KNOWN_IP_COUNTS
from generator.networks import random_ip


@dataclass(frozen=True)
class User:
    """One simulated user. habits.py explains every habit."""

    user_id: str
    description: str
    home_city: str
    work_city: str
    places: dict
    devices: dict
    providers: dict
    known_ips: dict  # place -> list of IP addresses from that place's provider
    usual_hour: float  # can be 24 or more, which means after midnight on the next date
    hour_spread: float
    usual_days: list
    logins_per_day: float
    mistype_percent: float
    new_ip_percent: float
    trips: dict | None


def create_users(seed=42):
    """Return the 15 users. The same seed always gives exactly the same users."""
    rng = Random(seed)
    used_ips = set()
    return [create_user(user_id, habits, used_ips, rng) for user_id, habits in HABITS.items()]


def create_user(user_id, habits, used_ips, rng):
    """Add the known IPs, and move the usual hour and the two chances a little."""
    changed = {
        "usual_hour": round(habits["usual_hour"] + rng.uniform(-0.5, 0.5), 2),
        "mistype_percent": round(habits["mistype_percent"] * rng.uniform(0.8, 1.2), 2),
        "new_ip_percent": round(habits["new_ip_percent"] * rng.uniform(0.8, 1.2), 2),
    }
    known_ips = {
        place: [unused_ip(provider, used_ips, rng) for _ in range(KNOWN_IP_COUNTS[place])]
        for place, provider in habits["providers"].items()
    }
    return User(user_id=user_id, known_ips=known_ips, **(habits | changed))


def unused_ip(provider, used_ips, rng):
    """A random IP that no other user has."""
    while True:
        ip = random_ip(provider, rng)
        if ip not in used_ips:
            used_ips.add(ip)
            return ip
