"""Streams new logins that continue the saved dataset, one at a time and without labels.

From src/aec: python -m generator.stream --seconds 1.5 --count 100
"""

import argparse
import time
from datetime import timedelta
from pathlib import Path
from random import Random

from generator.attacks import ATTACK_COUNTS, create_attacks
from generator.dataset import DATA_FOLDER, write_records
from generator.generate import START_DATE, create_history
from generator.normal_logins import create_normal_logins
from generator.surprises import BROWSER_CHANGES, add_surprises, change
from generator.travel import can_travel

# Attack logins of each type in the whole stream, if attacks are included. slow_attack needs at least 3.
LIVE_ATTACKS_PER_TYPE = 5


def stream_logins(
    seed=42, weeks=24, live_weeks=4, seconds_between=1.5, count=None, include_attacks=False, labels_path=None
):
    """Yield one LoginEvent at a time, in time order. next() waits seconds_between between two logins.

    seed and weeks say which dataset to continue. count=None sends all the logins.
    With attacks, the labels of the logins are saved in labels_path. They are never part of the stream.
    """
    pairs = create_live_logins(seed, weeks, live_weeks, include_attacks)[:count]
    if include_attacks:
        path = Path(labels_path or live_labels_file(seed, weeks))
        path.parent.mkdir(parents=True, exist_ok=True)
        write_records(path, [label for _, label in pairs])
    for i, (login, _) in enumerate(pairs):
        if i > 0:
            time.sleep(seconds_between)
        yield login


def live_labels_file(seed=42, weeks=24):
    return DATA_FOLDER / f"live_seed_{seed}_weeks_{weeks}_labels.jsonl"  # not committed to GitHub


def create_live_logins(seed=42, weeks=24, live_weeks=4, include_attacks=False):
    """Return the (login, label) pairs that come after the dataset, in time order.

    The dataset is created again in memory. Its files are not read or changed.
    """
    history, networks, normal_history = create_history(seed, weeks)
    users = [network.user for network in networks]
    new_devices = replaced_devices(normal_history, history)
    start_date = START_DATE + timedelta(days=weeks * 7)

    live = []
    for network in networks:
        user_id = network.user.user_id
        pairs = create_normal_logins(network, start_date, live_weeks * 7)
        pairs = [use_new_device(pair, new_devices.get(user_id, {})) for pair in pairs]
        live += remove_too_early(pairs, history, user_id)
    live = in_time_order(add_surprises(users, live, Random(f"{seed} live add_surprises")))

    if include_attacks:
        # An attack must be unusual compared to everything the user did before, also in the dataset.
        own_logins = [pair for pair in history if not pair[1].is_attack] + live
        start, end = history[-1][0].timestamp, live[-1][0].timestamp
        counts = {attack_type: [LIVE_ATTACKS_PER_TYPE] for attack_type in ATTACK_COUNTS}
        live += create_attacks(users, own_logins, Random(f"{seed} live add_attacks"), start, [end], counts)
    return in_time_order(live)


def replaced_devices(normal_history, history):
    """Return {user_id: {old device: new device}} for the devices that were replaced during the dataset."""
    old_device = {login.login_id: login.device for login, _ in normal_history}
    replaced = {}
    for login, label in history:
        if not label.is_attack and login.device != old_device[login.login_id]:
            replaced.setdefault(login.user_id, {})[old_device[login.login_id]] = login.device
    return replaced


def use_new_device(pair, new_devices):
    login, label = pair
    if login.device not in new_devices:
        return pair
    device = new_devices[login.device]
    browser = BROWSER_CHANGES.get((device, login.browser), login.browser)
    return change(pair, label.scenario, device=device, browser=browser)


def remove_too_early(pairs, history, user_id):
    """Remove live logins that are not after the whole dataset, or that the user couldn't reach in time.

    This happens only on the first day, because the last shifts of the dataset can end after midnight.
    """
    dataset_end = history[-1][0].timestamp
    last_logins = [login for login, _ in history if login.user_id == user_id][-2:]  # the last one can be an attack
    return [
        (login, label)
        for login, label in pairs
        if login.timestamp > dataset_end
        and all(can_travel(last.city, last.timestamp, login.city, login.timestamp) for last in last_logins)
    ]


def in_time_order(pairs):
    return sorted(pairs, key=lambda pair: pair[0].timestamp)


def main():
    parser = argparse.ArgumentParser(description="Print new logins that continue the dataset, one JSON per line.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--weeks", type=int, default=24, help="length of the dataset that the stream continues")
    parser.add_argument("--live-weeks", type=int, default=4, help="length of the stream")
    parser.add_argument("--seconds", type=float, default=1.5, help="seconds between two logins, 0 for no waiting")
    parser.add_argument("--count", type=int, help="how many logins to send. The default is all of them")
    parser.add_argument("--attacks", action="store_true", help="include attacks, and save the labels in the data folder")
    options = parser.parse_args()
    if options.weeks < 1 or options.live_weeks < 1:
        parser.error("--weeks and --live-weeks must be at least 1")
    if options.seconds < 0:
        parser.error("--seconds can't be negative")
    if options.count is not None and options.count < 1:
        parser.error("--count must be at least 1")

    logins = stream_logins(
        options.seed, options.weeks, options.live_weeks, options.seconds, options.count, options.attacks
    )
    try:
        for login in logins:
            print(login.model_dump_json(), flush=True)
    except KeyboardInterrupt:
        pass  # Ctrl+C stops the stream


if __name__ == "__main__":
    main()
