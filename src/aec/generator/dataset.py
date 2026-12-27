"""Saves the login history as a dataset, split by time into train, validation and test, and loads it back.

From src/aec: python -m generator.dataset --seed 42 --weeks 24
"""

import argparse
import json
import platform
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from generator.attacks import ATTACK_COUNTS
from generator.generate import create_logins
from generator.periods import period_end_times
from generator.surprises import SURPRISE_PERCENT
from login_event import LoginEvent, LoginLabel

DATA_FOLDER = Path(__file__).parent.parent / "data"  # not committed to GitHub
COMMAND = "python -m generator.dataset"  # creates the default dataset
PARTS = ["train", "validation", "test"]  # the periods of periods.py, in the same order


def dataset_folder(seed=42, weeks=24):
    return DATA_FOLDER / f"seed_{seed}_weeks_{weeks}"


def split_by_time(pairs):
    """Return {part: pairs}. The pairs must be in time order."""
    train_end, validation_end, _ = period_end_times([login for login, _ in pairs])
    parts = {part: [] for part in PARTS}
    for login, label in pairs:
        # A login exactly on a boundary belongs to the later part, as in attacks.py.
        if login.timestamp < train_end:
            part = "train"
        elif login.timestamp < validation_end:
            part = "validation"
        else:
            part = "test"
        parts[part].append((login, label))
    return parts


def save_dataset(seed=42, weeks=24, folder=None):
    """Create the logins and save them. Return the content of info.json."""
    folder = Path(folder or dataset_folder(seed, weeks))
    folder.mkdir(parents=True, exist_ok=True)
    parts = split_by_time(create_logins(seed, weeks))
    for part, pairs in parts.items():
        write_records(logins_file(folder, part), [login for login, _ in pairs])
        write_records(labels_file(folder, part), [label for _, label in pairs])
    # No creation time here, because the same seed must give identical files.
    info = {
        "seed": seed,
        "weeks": weeks,
        "versions": {"python": platform.python_version(), "pydantic": version("pydantic")},
        "parts": {part: describe(pairs) for part, pairs in parts.items()},
    }
    write_text(folder / "info.json", json.dumps(info, indent=2) + "\n")
    return info


def load_part(part, with_labels, folder=None):
    """Load "train", "validation" or "test", in time order. Every login is checked against LoginEvent.

    Returns (login, label) pairs, or only the logins. Without labels, the label file is never opened.
    """
    if part not in PARTS:
        raise ValueError(f"part must be one of {PARTS}")
    folder = Path(folder or dataset_folder())
    if not logins_file(folder, part).exists():
        raise FileNotFoundError(f"There is no dataset in {folder}. To create it, run this from src/aec:\n{COMMAND}")
    logins = read_records(logins_file(folder, part), LoginEvent)
    if not with_labels:
        return logins
    labels = read_records(labels_file(folder, part), LoginLabel)
    label_of = {label.login_id: label for label in labels}
    login_ids = {login.login_id for login in logins}
    if not len(logins) == len(labels) == len(login_ids) or login_ids != set(label_of):
        raise ValueError(f"every login in {part} must have exactly one label")
    return [(login, label_of[login.login_id]) for login in logins]


def describe(pairs):
    """The dates of one part, and how many logins of each type it has."""
    scenarios = Counter(label.scenario for _, label in pairs)
    surprises = {name: scenarios[name] for name in SURPRISE_PERCENT}
    attacks = {name: scenarios[name] for name in ATTACK_COUNTS}
    return {
        "start": pairs[0][0].timestamp.isoformat(),
        "end": pairs[-1][0].timestamp.isoformat(),
        "logins": len(pairs),
        "normal": scenarios["normal"] + scenarios["regular_trip"],
        "surprises": surprises,
        "attacks": attacks,
    }


def logins_file(folder, part):
    return folder / f"{part}_logins.jsonl"


def labels_file(folder, part):
    return folder / f"{part}_labels.jsonl"


def write_records(path, records):
    """Write one JSON record per line."""
    write_text(path, "".join(record.model_dump_json() + "\n" for record in records))


def read_records(path, record_type):
    return [record_type.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_text(path, text):
    # A fixed encoding and line ending, so that Windows and Mac write the same file.
    path.write_text(text, encoding="utf-8", newline="\n")


def accept_any_folder_name():
    """Printing a path never stops the program.

    When the output goes to a file, Windows can use an encoding without Hebrew letters.
    It then gets the code of each letter instead.
    """
    sys.stdout.reconfigure(errors="backslashreplace")


def main():
    parser = argparse.ArgumentParser(description="Create the dataset and save it in the data folder.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--weeks", type=int, default=24)
    options = parser.parse_args()
    if options.weeks < 1:
        parser.error("--weeks must be at least 1")
    accept_any_folder_name()
    info = save_dataset(options.seed, options.weeks)
    print(json.dumps(info, indent=2))
    print(f"Saved in {dataset_folder(options.seed, options.weeks)}")


if __name__ == "__main__":
    main()
