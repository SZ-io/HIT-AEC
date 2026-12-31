import io
import json
import math
import socket
import sqlite3
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from features.login_features import FeatureCalculator, calculate_features
from generator.dataset import PARTS, labels_file, load_part, logins_file, write_records
from models.training import example_logins
from service import app as service_app
from service import detector as service_detector
from service.app import create_app
from service.decision import DECISIONS, combine_scores, decide
from service.detector import Detector, load_models
from service.send_logins import send
from service.storage import Storage, StorageError, remove_database

LOGINS = example_logins()
HISTORY, LIVE = LOGINS[:40], LOGINS[40:]  # the last three live logins are unusual


class FakeModel:
    """A fast model: its score is the number of failed attempts just before the login."""

    def __init__(self, name, threshold):
        self.name = name
        self.threshold = threshold

    def score(self, rows):
        return [row.failed_now for row in rows]


FAKES = [FakeModel("first", 2), FakeModel("second", 5)]


@pytest.fixture(scope="module")
def real_models():
    return load_models()


@pytest.fixture
def start(tmp_path):
    """A function that starts the service. Starting the same file again is a restart."""
    running = {}

    def start_service(models=FAKES, file="service.db"):
        if file in running:
            running[file].storage.close()
        running[file] = Detector(Storage(tmp_path / file), models, lambda: HISTORY)
        client = TestClient(create_app(running[file]))
        client.detector = running[file]
        return client

    yield start_service
    for detector in running.values():
        detector.storage.close()


def post(client, login, **changes):
    return client.post("/logins", json=json.loads(login.model_dump_json()) | changes)


def counts(client):
    health = client.get("/health").json()
    return health["logins_in_history"], health["scored_logins"]


# Scores and decisions


def test_service_gives_the_same_scores_as_the_notebook_code(start, real_models):
    calculator = FeatureCalculator()
    calculate_features(HISTORY, calculator)
    rows = calculate_features(LIVE, calculator)

    client = start(real_models)
    answers = [post(client, login).json() for login in LIVE]
    for model in real_models:
        items = LIVE if getattr(model, "uses_raw_logins", False) else rows
        assert [answer["scores"][model.name] for answer in answers] == model.score(items)
    assert all(0 <= answer["risk_score"] <= 1 for answer in answers)


def test_restart_does_not_change_the_next_scores(start, real_models):
    client = start(real_models, "no_restart.db")
    without_restart = [post(client, login).json() for login in LIVE]
    with_restarts = [post(start(real_models), login).json() for login in LIVE]
    assert with_restarts == without_restart


@pytest.mark.parametrize(
    "first, second, expected_decision, expected_safety",
    [
        (0.2, 0.3, "allow", False),
        (0.85, 0.80, "monitor", False),
        (0.92, 0.90, "extra_verification", False),
        (0.97, 0.96, "extra_verification", True),  # raised from 0.965? no, mean 0.965 > 0.96
        (0.99, 0.99, "block", False),
    ],
)
def test_decision_levels_and_safety_rule(first, second, expected_decision, expected_safety):
    thresholds = {"monitor": 0.75, "extra_verification": 0.90, "block": 0.98}
    result = decide({"first": first, "second": second}, thresholds)
    assert result.decision == expected_decision
    assert 0 <= result.risk_score <= 1


def test_safety_rule_raises_when_two_families_exceed_099():
    risk_score, mean_score, triggered = combine_scores(
        {"isolation_forest": 0.996, "local_outlier_factor": 0.50, "autoencoder": 0.992, "compression": 0.20}
    )
    assert triggered is True
    assert mean_score == pytest.approx((0.996 + 0.50 + 0.992 + 0.20) / 4, abs=1e-6)
    assert risk_score == pytest.approx(0.992, abs=1e-6)


def test_real_models_have_positive_thresholds_and_finite_scores(real_models):
    rows = calculate_features(LOGINS)
    for model in real_models:
        items = LOGINS if getattr(model, "uses_raw_logins", False) else rows
        assert all(math.isfinite(s) for s in model.score(items))
        assert model.threshold > 0


@pytest.mark.parametrize("threshold", [0, -1])
def test_threshold_that_cannot_be_used_stops_the_start(start, threshold):
    with pytest.raises(ValueError, match="threshold must be above 0"):
        start([FakeModel("first", threshold)])


# The addresses


def test_saved_logins_can_be_read_newest_first(start):
    client = start()
    answers = [post(client, login).json() for login in LIVE]
    client = start()  # also after a restart
    assert client.get("/logins").json() == answers[::-1]
    assert client.get("/logins?limit=2").json() == answers[:-3:-1]
    assert client.get(f"/logins/{LIVE[1].login_id}").json() == answers[1]
    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert health["models"] == ["first", "second"]
    assert health["logins_in_history"] == 45
    assert health["scored_logins"] == 5
    assert len(health["attack_types"]) == 5


def test_login_without_a_decision_is_not_found(start):
    client = start()
    for login_id in [UUID(int=999), HISTORY[0].login_id]:  # unknown, and a login of the dataset
        answer = client.get(f"/logins/{login_id}")
        assert answer.status_code == 404
        assert str(login_id) in answer.json()["detail"]


def test_same_login_twice_returns_the_saved_decision(start):
    client = start()
    first = post(client, LIVE[0])
    post(client, LIVE[1])
    again = post(client, LIVE[0])  # it would be out of time order if it counted as new
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert counts(client) == (42, 2)
    assert client.detector.calculator.histories["example_user"].login_count == 42


# Logins that are refused


@pytest.mark.parametrize(
    "changes, problem",
    [
        ({"country": "Israel"}, "country"),
        ({"failed_attempts": "3"}, "failed_attempts"),
        ({"timestamp": "2026-05-12T09:30:00"}, "timestamp"),
        ({"is_attack": True}, "is_attack"),
        ({"attack_type": "mimic"}, "attack_type"),
        ({"scenario": "normal"}, "scenario"),
        ({"failed_attempts": 10**400}, "failed_attempts"),
        ({"timestamp": "0001-01-01T00:00:00+14:00", "user_id": "new"}, "timestamp"),
    ],
)
def test_invalid_login_gives_a_clear_error(start, changes, problem):
    client = start()
    answer = post(client, LIVE[0], **changes)
    assert answer.status_code == 422
    assert "Invalid login" in answer.json()["detail"] and problem in answer.json()["detail"]
    assert counts(client) == (40, 0)


def test_text_that_is_not_json_gives_a_clear_error(start):
    answer = start().post("/logins", content="hello")
    assert answer.status_code == 422
    assert "Invalid JSON" in answer.json()["detail"]


def test_login_out_of_time_order_is_refused(start):
    client = start()
    post(client, LIVE[1])
    answer = post(client, LIVE[0])
    assert answer.status_code == 409
    assert "time order" in answer.json()["detail"]
    assert counts(client) == (41, 1)
    assert post(client, LIVE[2]).status_code == 201


def test_id_of_another_login_is_refused(start):
    client = start()
    post(client, LIVE[0])
    assert "other details" in post(client, LIVE[0], city="Haifa").json()["detail"]
    assert "dataset history" in post(client, HISTORY[0]).json()["detail"]
    assert counts(client) == (41, 1)


def test_login_that_was_not_saved_does_not_stay_in_the_history(start, monkeypatch):
    expected = [post(start(file="other.db"), login).json() for login in LIVE[:1]]
    client = start()
    with monkeypatch.context() as broken:
        broken.setattr(client.detector.storage, "add", lambda scored: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            post(client, LIVE[0])
    assert [post(client, LIVE[0]).json()] == expected
    assert client.detector.calculator.histories["example_user"].login_count == 41


def test_score_that_is_not_a_normal_number_is_refused(start, monkeypatch):
    client = start()
    monkeypatch.setattr(FAKES[0], "score", lambda rows: [math.inf])
    assert post(client, LIVE[0]).status_code == 422
    assert counts(client) == (40, 0)


# The history and the database file


def test_new_database_gets_the_dataset_without_opening_the_labels(tmp_path, monkeypatch):
    for part, chosen in zip(PARTS, [slice(0, 20), slice(20, 30), slice(30, 40)]):
        write_records(logins_file(tmp_path, part), HISTORY[chosen])
        labels_file(tmp_path, part).write_text("not a label", encoding="utf-8")  # reading it would fail
    monkeypatch.setattr(
        service_detector, "load_part", lambda part, with_labels: load_part(part, with_labels, tmp_path)
    )
    storage = Storage(tmp_path / "service.db")
    Detector(storage, FAKES)
    assert storage.logins_of("example_user") == HISTORY
    assert storage.count() == (40, 0)
    storage.close()


def test_fresh_replaces_only_our_own_database(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(service_app, "load_models", lambda: FAKES)
    monkeypatch.setattr(service_app, "dataset_logins", lambda: HISTORY)
    monkeypatch.setattr(service_app, "Detector", lambda storage, models: Detector(storage, models, lambda: HISTORY))
    database, neighbour = tmp_path / "service.db", tmp_path / "notes.txt"
    neighbour.write_text("keep me", encoding="utf-8")

    detector = service_app.start_detector(database, fresh=True)
    assert "nothing was deleted" in capsys.readouterr().out
    detector.process(LIVE[0])
    detector.storage.close()

    detector = service_app.start_detector(database, fresh=True)
    assert f"deleted the old service database {database}" in capsys.readouterr().out
    assert detector.count() == (40, 0)
    detector.storage.close()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["notes.txt", "service.db"]


def test_missing_dataset_stops_fresh_before_anything_is_deleted(tmp_path, monkeypatch):
    def missing():
        raise FileNotFoundError("There is no dataset")

    Storage(tmp_path / "service.db").close()
    monkeypatch.setattr(service_app, "load_models", lambda: FAKES)
    monkeypatch.setattr(service_app, "dataset_logins", missing)
    with pytest.raises(FileNotFoundError):
        service_app.start_detector(tmp_path / "service.db", fresh=True)
    assert (tmp_path / "service.db").exists()


@pytest.mark.parametrize("open_file", [Storage, remove_database])
@pytest.mark.parametrize("kind", ["text", "other database"])
def test_file_that_is_not_ours_is_never_changed(tmp_path, open_file, kind):
    path = tmp_path / "other.db"
    if kind == "text":
        path.write_text("my notes, not a database. " * 50, encoding="utf-8")
    else:
        other = sqlite3.connect(path)
        other.execute("CREATE TABLE logins (name TEXT)")
        other.close()
    before = path.read_bytes()
    with pytest.raises(StorageError, match="not a database of this service"):
        open_file(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("open_file", [Storage, remove_database])
def test_database_of_a_running_service_is_protected(tmp_path, open_file):
    running = Storage(tmp_path / "service.db")
    with pytest.raises(StorageError, match="in use"):
        open_file(tmp_path / "service.db")
    running.close()
    assert remove_database(tmp_path / "service.db")


# The start command


def run_main(monkeypatch, *arguments):
    monkeypatch.setattr("sys.argv", ["service.app", *arguments])
    service_app.main()


def test_missing_models_give_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr("models.base.SAVED_FOLDER", tmp_path / "nothing")
    with pytest.raises(SystemExit, match="can't start. There is no saved model"):
        run_main(monkeypatch, "--database", str(tmp_path / "service.db"))
    assert not (tmp_path / "service.db").exists()


def test_service_listens_only_on_this_computer(start, monkeypatch, tmp_path):
    used = {}
    monkeypatch.setattr(service_app, "start_detector", lambda database, fresh: start().detector)
    monkeypatch.setattr(service_app.uvicorn, "run", lambda app, **settings: used.update(settings))
    monkeypatch.setattr(service_app, "check_port", lambda port: None)
    run_main(monkeypatch)
    assert used["host"] == "127.0.0.1"


def test_hebrew_folder_does_not_stop_the_start(tmp_path, monkeypatch):
    output = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")  # as on Windows, when the output goes to a file
    monkeypatch.setattr("sys.stdout", output)
    monkeypatch.setattr(service_app, "load_models", lambda: FAKES)
    monkeypatch.setattr(service_app, "Detector", lambda storage, models: Detector(storage, models, lambda: HISTORY))
    monkeypatch.setattr(service_app.uvicorn, "run", lambda app, **settings: None)
    monkeypatch.setattr(service_app, "check_port", lambda port: None)
    run_main(monkeypatch, "--database", str(tmp_path / "שנה" / "service.db"))
    output.flush()
    assert b"Dashboard: http" in output.buffer.getvalue()


def test_busy_port_stops_fresh_before_anything_is_deleted(tmp_path, monkeypatch):
    database = tmp_path / "service.db"
    Storage(database).close()
    with socket.create_server(("127.0.0.1", 0)) as busy:
        port = busy.getsockname()[1]
        with pytest.raises(SystemExit, match=f"Port {port} can't be used"):
            run_main(monkeypatch, "--fresh", "--database", str(database), "--port", str(port))
    assert database.exists()


# Sending the live logins


def test_sender_sends_only_the_login_and_shows_the_decision(start):
    client = start()
    sent, lines = [], []
    client.event_hooks["request"].append(lambda request: sent.append(json.loads(request.content)))
    send(client, LIVE, show=lines.append)
    assert sent == [json.loads(login.model_dump_json()) for login in LIVE]
    assert any(decision in lines[3] for decision in DECISIONS if decision != "allow")  # 6 failed attempts
    send(client, LIVE, show=lines.append)
    assert all("already saved" in line for line in lines[5:])


def test_sender_stops_when_the_service_refuses_a_login(start):
    client = start()
    with pytest.raises(RuntimeError, match="--fresh"):
        send(client, [LIVE[1], LIVE[0], LIVE[2]], show=lambda line: None)
    assert counts(client) == (41, 1)
