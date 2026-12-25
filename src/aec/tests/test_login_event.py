import json

import pytest
from pydantic import ValidationError

from login_event import LoginEvent, LoginLabel

VALID_LOGIN = {
    "login_id": "7b0c4c1e-5d0f-4b57-9a53-2f6c1f0e8a11",
    "user_id": "user_01",
    "timestamp": "2026-05-12T09:30:00+03:00",
    "city": "Tel Aviv",
    "country": "IL",
    "device": "MacBook",
    "browser": "Safari",
    "isp": "Bezeq",
    "ip_address": "79.176.10.25",
    "failed_attempts": 0,
}

NORMAL_LABEL = {
    "login_id": VALID_LOGIN["login_id"],
    "is_attack": False,
    "attack_type": None,
    "scenario": "business_trip",
}


def read_login(data):
    return LoginEvent.model_validate_json(json.dumps(data))


def read_label(data):
    return LoginLabel.model_validate_json(json.dumps(data))


def assert_login_rejected(data, field):
    """The login is rejected, and the error names the field that caused it."""
    with pytest.raises(ValidationError) as error:
        read_login(data)
    assert {e["loc"][0] for e in error.value.errors()} == {field}


def test_valid_login_is_unchanged_after_reading_and_writing():
    login = read_login(VALID_LOGIN)
    assert json.loads(login.model_dump_json()) == VALID_LOGIN


def test_ipv6_address_is_accepted():
    read_login({**VALID_LOGIN, "ip_address": "2001:db8::1"})


@pytest.mark.parametrize("field", VALID_LOGIN)
def test_missing_field_is_rejected(field):
    login = {name: value for name, value in VALID_LOGIN.items() if name != field}
    assert_login_rejected(login, field)


def test_unexpected_field_is_rejected():
    assert_login_rejected({**VALID_LOGIN, "distance_km": 5}, "distance_km")


@pytest.mark.parametrize("field, value", [("is_attack", True), ("attack_type", "mimic"), ("scenario", "mimic")])
def test_login_with_a_label_is_rejected(field, value):
    assert_login_rejected({**VALID_LOGIN, field: value}, field)


@pytest.mark.parametrize(
    "field, value",
    [
        ("login_id", "not-a-uuid"),
        ("user_id", 1),
        ("timestamp", 1778567400),
        ("timestamp", "1778567400"),
        ("timestamp", "yesterday"),
        ("timestamp", "2026-05-12T09:30:00"),  # no time zone
        ("city", None),
        ("city", "  "),
        ("country", "Israel"),
        ("device", 1),
        ("browser", 1),
        ("isp", 1),
        ("ip_address", "999.1.1.1"),
        ("ip_address", 5),
        ("failed_attempts", "3"),
        ("failed_attempts", 1.5),
        ("failed_attempts", True),
        ("failed_attempts", -1),
    ],
)
def test_invalid_value_is_rejected(field, value):
    assert_login_rejected({**VALID_LOGIN, field: value}, field)


def test_valid_labels_are_accepted():
    read_label(NORMAL_LABEL)
    read_label({**NORMAL_LABEL, "is_attack": True, "attack_type": "mimic"})


def test_attack_without_attack_type_is_rejected():
    with pytest.raises(ValidationError, match="an attack must have an attack_type"):
        read_label({**NORMAL_LABEL, "is_attack": True})


def test_normal_login_with_attack_type_is_rejected():
    with pytest.raises(ValidationError, match="a normal login must not have an attack_type"):
        read_label({**NORMAL_LABEL, "attack_type": "mimic"})
