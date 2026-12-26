"""Creates the full login history of all users. This is the function that other code calls."""

from datetime import date
from random import Random

from generator.attacks import add_attacks
from generator.normal_logins import create_normal_logins
from generator.surprises import add_surprises
from generator.users import create_users

START_DATE = date(2026, 1, 4)  # a Sunday

# Functions that add to or change the normal logins, run in this order. See "Adding attacks" in README.md.
EXTRA_STEPS = [add_surprises, add_attacks]


def create_logins(seed=42, weeks=24):
    """Return (LoginEvent, LoginLabel) pairs in time order. The same seed always gives the same pairs."""
    users = create_users(seed)
    pairs = []
    for user in users:
        # Each user and each step has its own random generator, so one doesn't affect the others.
        pairs += create_normal_logins(user, START_DATE, weeks * 7, Random(f"{seed} {user.user_id}"))
    for step in EXTRA_STEPS:
        pairs = step(users, pairs, Random(f"{seed} {step.__name__}"))
    return sorted(pairs, key=lambda pair: pair[0].timestamp)
