import hashlib
import json
import sys

import pytest

from generator import stream
from generator.dataset import PARTS, read_records, save_dataset
from generator.generate import create_history, create_logins
from generator.stream import create_live_logins, live_labels_file, main, stream_logins
from generator.travel import can_travel
from login_event import LoginEvent, LoginLabel

SEED, WEEKS = 42, 24
ATTACK_TYPES = {"password_guessing", "mimic", "known_network", "impossible_travel", "slow_attack"}

# The logins and labels of the default dataset, after the fix for given-up IPs and devices. If you change the
# users, surprises or attacks on purpose, this test fails, and the new hash belongs here.
DATASET_HASH = "279133832cd925d172b10c37c55f0fe160723ae27dd114b0eb596576ed05f69b"

with_and_without_attacks = pytest.mark.parametrize("live", [False, True], indirect=True, ids=["normal", "attacks"])


@pytest.fixture(scope="module")
def dataset():
    return create_logins(SEED, WEEKS)


@pytest.fixture(scope="module")
def labels_path(tmp_path_factory):
    return tmp_path_factory.mktemp("live") / "labels.jsonl"


@pytest.fixture(scope="module")
def live(request, labels_path):
    """All the logins of the stream, with or without attacks."""
    return list(stream_logins(SEED, seconds_between=0, include_attacks=request.param, labels_path=labels_path))


@with_and_without_attacks
def test_stream_starts_after_the_dataset(live, dataset):
    dataset_end = max(login.timestamp for login, _ in dataset)
    assert live[0].timestamp > dataset_end
    # It starts right away, and covers about 4 weeks.
    assert (live[0].timestamp - dataset_end).days < 1
    assert 27 <= (live[-1].timestamp - dataset_end).days <= 28


@with_and_without_attacks
def test_no_login_id_is_repeated(live, dataset):
    ids = [login.login_id for login in live] + [login.login_id for login, _ in dataset]
    assert len(ids) == len(set(ids))


@with_and_without_attacks
def test_stream_is_in_time_order(live):
    times = [login.timestamp for login in live]
    assert times == sorted(times)


@with_and_without_attacks
def test_every_login_is_valid_and_has_no_label(live):
    for login in live:
        assert type(login) is LoginEvent
        text = login.model_dump_json()
        assert LoginEvent.model_validate_json(text) == login
        assert set(json.loads(text)) == set(LoginEvent.model_fields)
        assert not [name for name in ATTACK_TYPES | {"is_attack", "attack_type", "scenario"} if name in text]


@with_and_without_attacks
def test_stream_has_the_same_users(live, dataset):
    assert {login.user_id for login in live} == {login.user_id for login, _ in dataset}


@pytest.mark.parametrize("attacks", [False, True])
def test_same_seed_gives_the_same_stream(attacks):
    first = create_live_logins(SEED, include_attacks=attacks)
    assert create_live_logins(SEED, include_attacks=attacks) == first
    assert create_live_logins(SEED + 1, include_attacks=attacks) != first


@pytest.mark.parametrize("seed", [SEED, 7])
def test_device_changes_carry_over(seed):
    history, _, normal_history = create_history(seed, WEEKS)
    live = [login for login, _ in create_live_logins(seed)]
    before = {login.login_id: login.device for login, _ in normal_history}
    changes = {
        (login.user_id, before[login.login_id], login.device)
        for login, label in history
        if not label.is_attack and login.device != before[login.login_id]
    }
    assert changes
    for user_id, old, new in changes:
        devices = {login.device for login in live if login.user_id == user_id}
        assert old not in devices
        assert new in devices


@pytest.mark.parametrize("seed", [SEED, 7])
def test_home_ip_changes_carry_over(seed):
    _, networks, _ = create_history(seed, WEEKS)
    live = [login for login, _ in create_live_logins(seed)]
    used_new_ip = 0
    changed = [n for n in networks if n.known_ips["home"] != n.user.known_ips["home"]]
    assert changed
    for network in changed:
        ips = {str(login.ip_address) for login in live if login.user_id == network.user.user_id}
        assert network.user.known_ips["home"][0] not in ips
        used_new_ip += network.known_ips["home"][0] in ips
    # A user who is rarely at home may not use it in 4 weeks, or may change it again first.
    assert used_new_ip >= len(changed) / 2


def test_users_can_travel_from_the_dataset_to_the_stream(dataset):
    own = [login for login, label in dataset + create_live_logins(SEED) if not label.is_attack]
    for user_id in {login.user_id for login in own}:
        route = [login for login in own if login.user_id == user_id]
        assert all(can_travel(a.city, a.timestamp, b.city, b.timestamp) for a, b in zip(route, route[1:]))


def hash_of(folder):
    """One number for all the logins and labels of a saved dataset. Any difference in the files changes it."""
    names = [f"{part}_{kind}.jsonl" for part in PARTS for kind in ("logins", "labels")]
    content = b"".join((folder / name).read_bytes() for name in names)
    return hashlib.sha256(content).hexdigest()


def test_dataset_is_unchanged(tmp_path):
    save_dataset(SEED, WEEKS, tmp_path)
    assert hash_of(tmp_path) == DATASET_HASH


def test_streaming_does_not_touch_the_saved_files(tmp_path, monkeypatch):
    folder = tmp_path / f"seed_{SEED}_weeks_{WEEKS}"
    monkeypatch.setattr(stream, "DATA_FOLDER", tmp_path)
    save_dataset(SEED, WEEKS, folder)
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}
    list(stream_logins(SEED, WEEKS, seconds_between=0, include_attacks=True))
    assert {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()} == before
    assert {path.name for path in tmp_path.iterdir()} == {folder.name, live_labels_file(SEED, WEEKS).name}


def test_attacks_are_off_by_default_and_are_only_added():
    normal, mixed = create_live_logins(SEED), create_live_logins(SEED, include_attacks=True)
    assert not any(label.is_attack for _, label in normal)
    assert [pair for pair in mixed if not pair[1].is_attack] == normal
    types = [label.attack_type for _, label in mixed if label.is_attack]
    assert {name: types.count(name) for name in set(types)} == {name: 5 for name in ATTACK_TYPES}


def test_labels_are_saved_only_with_attacks(tmp_path):
    path = tmp_path / "labels.jsonl"
    list(stream_logins(SEED, seconds_between=0, count=5, labels_path=path))
    assert not path.exists()
    logins = list(stream_logins(SEED, seconds_between=0, count=300, include_attacks=True, labels_path=path))
    labels = read_records(path, LoginLabel)
    assert [label.login_id for label in labels] == [login.login_id for login in logins]
    assert any(label.is_attack for label in labels)


def test_waits_between_logins(monkeypatch):
    waits = []
    monkeypatch.setattr(stream.time, "sleep", waits.append)
    logins = stream_logins(SEED, count=3)
    next(logins)
    assert waits == []  # the first login comes immediately
    assert len(list(logins)) == 2
    assert waits == [1.5, 1.5]


def test_command_prints_one_json_per_line(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["stream", "--seconds", "0", "--count", "5"])
    main()
    lines = capsys.readouterr().out.splitlines()
    expected = [login for login, _ in create_live_logins()[:5]]
    assert [LoginEvent.model_validate_json(line) for line in lines] == expected
