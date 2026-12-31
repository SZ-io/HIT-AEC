"""End-to-end tests: send each of the 5 attack types through the real service and verify storage."""

import pytest
from fastapi.testclient import TestClient

from models.training import example_logins
from service.app import create_app
from service.decision import DECISIONS
from service.detector import Detector, load_models
from service.explain import BRUTE_FORCE, NO_TECHNIQUE, VALID_ACCOUNTS
from service.simulate import ATTACK_TYPES
from service.storage import Storage

HISTORY = example_logins()[:40]
VALID_MITRE = {VALID_ACCOUNTS, BRUTE_FORCE, NO_TECHNIQUE}


@pytest.fixture(scope="module")
def e2e_client(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("e2e") / "service.db"
    storage = Storage(db_path)
    detector = Detector(storage, load_models(), lambda: HISTORY)
    client = TestClient(create_app(detector))
    yield client
    storage.close()


@pytest.mark.parametrize("attack_type", list(ATTACK_TYPES))
def test_simulated_attack_flows_end_to_end_and_is_persisted(e2e_client, attack_type):
    response = e2e_client.post(f"/simulate/{attack_type}")
    assert response.status_code == 201
    scored = response.json()

    # Valid score, normalization, decision, explanation, and MITRE mapping.
    assert 0.0 <= scored["risk_score"] <= 1.0
    assert scored["decision"] in DECISIONS
    assert isinstance(scored["network_known"], bool)
    assert len(scored["normalized_scores"]) >= 4
    assert all(0.0 <= v <= 1.0 for v in scored["normalized_scores"].values())
    assert len(scored["reasons"]) >= 1
    assert all("text" in r and "impact" in r for r in scored["reasons"])
    assert scored["mitre_attack"] in VALID_MITRE

    # Check expected network knowledge for known_network vs new-network attacks.
    if attack_type == "known_network":
        assert scored["network_known"] is True
    elif attack_type in ("password_guessing", "mimic", "impossible_travel"):
        assert scored["network_known"] is False

    # Persisted in SQLite and retrievable via GET /logins/{login_id} and GET /feed.
    login_id = scored["login"]["login_id"]
    fetched = e2e_client.get(f"/logins/{login_id}")
    assert fetched.status_code == 200
    assert fetched.json() == scored

    feed = e2e_client.get("/feed").json()
    assert any(item["login"]["login_id"] == login_id for item in feed["logins"])
    assert set(feed["thresholds"]) == {"monitor", "extra_verification", "block"}
    assert sum(feed["counts"].values()) >= 1


def test_unknown_attack_simulation_returns_404(e2e_client):
    assert e2e_client.post("/simulate/does_not_exist").status_code == 404
