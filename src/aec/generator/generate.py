"""Creates the full login history of all users. This is the function that other code calls."""

from datetime import date
from random import Random

from generator.attacks import FinalState, add_attacks
from generator.normal_logins import UserNetwork, create_normal_logins
from generator.surprises import add_surprises
from generator.users import create_users

START_DATE = date(2026, 1, 4)  # a Sunday

# Functions that add to or change the normal logins, run in this order. README.md explains both.
EXTRA_STEPS = [add_surprises, add_attacks]


def create_logins(seed=42, weeks=24):
    """Return (LoginEvent, LoginLabel) pairs in time order. The same seed always gives the same pairs."""
    pairs, _, _ = create_history(seed, weeks)
    return pairs


def create_history(seed, weeks):
    """Return the pairs of create_logins, and what stream.py needs to continue them.

    That is the users' networks as they are at the end, and the normal logins before the extra steps.
    """
    users = create_users(seed)
    # Each user and each step has its own random generator, so one doesn't affect the others.
    networks = [UserNetwork(user, Random(f"{seed} {user.user_id}")) for user in users]
    normal_pairs = []
    for network in networks:
        normal_pairs += create_normal_logins(network, START_DATE, weeks * 7)
    pairs = normal_pairs
    for step in EXTRA_STEPS:
        # Only the attacks need to know what the users still have at the end.
        extra = [final_states(networks, normal_pairs, pairs)] if step is add_attacks else []
        pairs = step(users, pairs, Random(f"{seed} {step.__name__}"), *extra)
    return sorted(pairs, key=lambda pair: pair[0].timestamp), networks, normal_pairs


def final_states(networks, normal_pairs, pairs):
    """Return {user_id: FinalState}. normal_pairs are the logins before the surprises replaced any device."""
    replaced = replaced_devices(normal_pairs, pairs)
    return {
        network.user.user_id: FinalState(
            ips={ip for ips in network.known_ips.values() for ip in ips},
            replaced_devices=set(replaced.get(network.user.user_id, {})),
        )
        for network in networks
    }


def replaced_devices(normal_history, history):
    """Return {user_id: {old device: new device}} for the devices that were replaced during the history."""
    old_device = {login.login_id: login.device for login, _ in normal_history}
    replaced = {}
    for login, label in history:
        if not label.is_attack and login.device != old_device[login.login_id]:
            replaced.setdefault(login.user_id, {})[old_device[login.login_id]] = login.device
    return replaced
