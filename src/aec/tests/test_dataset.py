import json

import pytest
from pydantic import ValidationError

from generator.dataset import PARTS, load_part, save_dataset
from generator.generate import create_logins
from login_event import LoginEvent, LoginLabel

SEED, WEEKS = 42, 24
ATTACK_TYPES = {"password_guessing", "mimic", "known_network", "impossible_travel", "slow_attack"}

each_part = pytest.mark.parametrize("part", PARTS)


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("dataset")
    save_dataset(SEED, WEEKS, folder)
    return folder


def read_json_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_no_login_is_in_two_parts(folder):
    ids = [login.login_id for part in PARTS for login in load_part(part, with_labels=False, folder=folder)]
    assert len(ids) == len(set(ids))


def test_parts_are_in_time_order(folder):
    train, validation, test = [load_part(part, with_labels=False, folder=folder) for part in PARTS]
    assert max(e.timestamp for e in train) < min(e.timestamp for e in validation)
    assert max(e.timestamp for e in validation) < min(e.timestamp for e in test)


@each_part
def test_login_files_have_no_labels(folder, part):
    # Exactly the fields of a login, so also no attack type and no scenario.
    for record in read_json_lines(folder / f"{part}_logins.jsonl"):
        assert set(record) == set(LoginEvent.model_fields)
    text = (folder / f"{part}_logins.jsonl").read_text(encoding="utf-8")
    scenarios = {label.scenario for _, label in create_logins(SEED, WEEKS)}
    assert not [scenario for scenario in scenarios if scenario in text]


@each_part
def test_every_login_has_exactly_one_label(folder, part):
    login_ids = [record["login_id"] for record in read_json_lines(folder / f"{part}_logins.jsonl")]
    label_ids = [record["login_id"] for record in read_json_lines(folder / f"{part}_labels.jsonl")]
    assert len(label_ids) == len(set(label_ids))
    assert sorted(login_ids) == sorted(label_ids)


def test_loading_gives_back_what_was_saved(folder):
    created = create_logins(SEED, WEEKS)
    loaded = [pair for part in PARTS for pair in load_part(part, with_labels=True, folder=folder)]
    assert loaded == created
    assert all(isinstance(login, LoginEvent) and isinstance(label, LoginLabel) for login, label in loaded)
    # Two equal times can have different time zones, so the offsets are compared separately.
    assert [e.timestamp.utcoffset() for e, _ in loaded] == [e.timestamp.utcoffset() for e, _ in created]


@each_part
def test_loading_without_labels_gives_only_logins(folder, part):
    pairs = load_part(part, with_labels=True, folder=folder)
    assert load_part(part, with_labels=False, folder=folder) == [login for login, _ in pairs]


def test_same_seed_gives_identical_files(folder, tmp_path):
    save_dataset(SEED, WEEKS, tmp_path)
    names = sorted(path.name for path in folder.iterdir())
    assert len(names) == 7  # two files for each part, and info.json
    assert names == sorted(path.name for path in tmp_path.iterdir())
    for name in names:
        assert (folder / name).read_bytes() == (tmp_path / name).read_bytes()


def test_other_seed_gives_other_logins(folder, tmp_path):
    save_dataset(SEED + 1, WEEKS, tmp_path)
    assert (folder / "train_logins.jsonl").read_bytes() != (tmp_path / "train_logins.jsonl").read_bytes()


@pytest.mark.parametrize("part, count", [("train", 8), ("validation", 15), ("test", 40)])
def test_every_part_has_its_attacks(folder, part, count):
    # The exact counts also show that the split uses the same boundaries as attacks.py.
    types = [label.attack_type for _, label in load_part(part, with_labels=True, folder=folder) if label.is_attack]
    assert {name: types.count(name) for name in set(types)} == {name: count for name in ATTACK_TYPES}


@each_part
def test_info_matches_the_files(folder, part):
    info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    assert (info["seed"], info["weeks"]) == (SEED, WEEKS)
    pairs = load_part(part, with_labels=True, folder=folder)
    counts = info["parts"][part]
    assert counts["start"] == pairs[0][0].timestamp.isoformat()
    assert counts["end"] == pairs[-1][0].timestamp.isoformat()
    assert counts["logins"] == len(pairs)
    assert counts["normal"] + sum(counts["surprises"].values()) + sum(counts["attacks"].values()) == len(pairs)
    assert sum(counts["attacks"].values()) == sum(label.is_attack for _, label in pairs)


def test_loading_rejects_an_invalid_login(tmp_path):
    save_dataset(SEED, 4, tmp_path)
    path = tmp_path / "train_logins.jsonl"
    first, rest = path.read_text(encoding="utf-8").split("\n", 1)
    path.write_text(json.dumps(json.loads(first) | {"is_attack": False}) + "\n" + rest, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_part("train", with_labels=False, folder=tmp_path)


def test_loading_rejects_a_missing_label(tmp_path):
    save_dataset(SEED, 4, tmp_path)
    path = tmp_path / "train_labels.jsonl"
    path.write_text(path.read_text(encoding="utf-8").split("\n", 1)[1], encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one label"):
        load_part("train", with_labels=True, folder=tmp_path)
    assert load_part("train", with_labels=False, folder=tmp_path)
