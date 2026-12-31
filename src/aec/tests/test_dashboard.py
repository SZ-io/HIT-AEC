"""The page itself and its data. How it looks and updates is checked by hand, in a browser."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from models.training import example_logins
from service.app import DASHBOARD, create_app
from service.decision import DECISIONS
from service.detector import Detector
from service.storage import Storage

LOGINS = example_logins()
HISTORY, LIVE = LOGINS[:40], LOGINS[40:]


class FakeModel:
    """A fast model: its score is the number of failed attempts just before the login."""

    def __init__(self, name, threshold):
        self.name = name
        self.threshold = threshold

    def score(self, rows):
        return [row.failed_now for row in rows]


@pytest.fixture
def client(tmp_path):
    storage = Storage(tmp_path / "service.db")
    yield TestClient(create_app(Detector(storage, [FakeModel("first", 2), FakeModel("second", 5)], lambda: HISTORY)))
    storage.close()


def post(client, login, **changes):
    answer = client.post("/logins", json=json.loads(login.model_dump_json()) | changes)
    assert answer.status_code == 201
    return answer.json()


@pytest.mark.parametrize(
    "address, kind", [("/", "text/html"), ("/dashboard.css", "text/css"), ("/dashboard.js", "javascript")]
)
def test_service_sends_the_page(client, address, kind):
    answer = client.get(address)
    assert answer.status_code == 200
    assert kind in answer.headers["content-type"]
    assert answer.headers["cache-control"] == "no-cache"


def test_the_page_does_not_hide_the_other_addresses(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/nothing").status_code == 404


def test_feed_without_logins_is_empty(client):
    # The logins of the dataset are only history, so they are not in the feed.
    feed = client.get("/feed").json()
    assert feed["counts"] == dict.fromkeys(DECISIONS, 0)
    assert feed["logins"] == []
    assert set(feed["thresholds"]) == {"monitor", "extra_verification", "block"}


def test_feed_has_the_newest_logins_first_and_counts_all_of_them(client):
    answers = [post(client, login, failed_attempts=failed) for login, failed in zip(LIVE, [0, 0, 3, 6, 6])]
    feed = client.get("/feed?limit=2").json()
    assert feed["logins"] == answers[:-3:-1]
    assert sum(feed["counts"].values()) == 5
    assert set(feed["counts"]) == set(DECISIONS)


def test_page_has_a_label_and_a_color_for_every_decision():
    script = (DASHBOARD / "dashboard.js").read_text(encoding="utf-8")
    style = (DASHBOARD / "dashboard.css").read_text(encoding="utf-8")
    for decision in DECISIONS:
        found = re.search(rf'{decision}: {{ label: "\w+", countLabel: "[\w ]+", style: "(\w+)" }}', script)
        assert found, f"dashboard.js doesn't know the decision {decision}"
        assert f".{found[1]} {{ --color:" in style


def test_page_loads_nothing_from_the_internet_and_never_writes_html():
    for path in DASHBOARD.iterdir():
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"https?:|//\w+\.|@import", text), f"{path.name} has an outside address"
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", text)


def test_stream_start_and_stop_endpoints_toggle_feed_state(tmp_path):
    class FakeStream:
        def __init__(self):
            self.is_running = False

        def start(self, seconds=None, include_attacks=None):
            self.is_running = True
            return True

        def stop(self):
            self.is_running = False
            return False

    storage = Storage(tmp_path / "stream.db")
    try:
        app = create_app(
            Detector(storage, [FakeModel("first", 2), FakeModel("second", 5)], lambda: HISTORY),
            stream_controller=FakeStream(),
        )
        client = TestClient(app)
        assert client.get("/feed").json()["streaming"] is False
        assert client.post("/stream/start").json() == {"streaming": True}
        assert client.get("/feed").json()["streaming"] is True
        assert client.post("/stream/stop").json() == {"streaming": False}
        assert client.get("/feed").json()["streaming"] is False
    finally:
        storage.close()
