"""Builds realistic, label-free simulated attacks and runs them through the live detector.

Each button uses a dedicated demo persona whose normal 30-day history is seeded lazily into
the database on first use, so concurrent send_logins traffic on user_01..user_15 never collides.
"""

from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
from uuid import uuid4

from login_event import LoginEvent

ATTACK_TYPES = {
    "password_guessing": "Password guessing",
    "mimic": "Mimic",
    "known_network": "Known network",
    "impossible_travel": "Impossible travel",
    "slow_attack": "Slow attack",
}

_IL_TZ = timezone(timedelta(hours=3))
_NL_TZ = timezone(timedelta(hours=2))
_BASE_START = datetime(2026, 6, 1, 9, 0, tzinfo=_IL_TZ)

_PERSONAS = {
    "password_guessing": {
        "user_id": "amir",
        "city": "Ramat Gan",
        "country": "IL",
        "device": "Laptop",
        "browser": "Chrome",
        "isp": "Bezeq",
        "ip": IPv4Address("79.176.10.1"),
    },
    "mimic": {
        "user_id": "noa",
        "city": "Tel Aviv",
        "country": "IL",
        "device": "Laptop",
        "browser": "Chrome",
        "isp": "Bezeq",
        "ip": IPv4Address("79.176.20.1"),
    },
    "known_network": {
        "user_id": "maya",
        "city": "Haifa",
        "country": "IL",
        "device": "Phone",
        "browser": "Safari",
        "isp": "Partner",
        "ip": IPv4Address("79.176.30.1"),
    },
    "impossible_travel": {
        "user_id": "yossi",
        "city": "Tel Aviv",
        "country": "IL",
        "device": "Laptop",
        "browser": "Chrome",
        "isp": "Cellcom",
        "ip": IPv4Address("79.176.40.1"),
    },
    "slow_attack": {
        "user_id": "lior",
        "city": "Holon",
        "country": "IL",
        "device": "Laptop",
        "browser": "Chrome",
        "isp": "HOT",
        "ip": IPv4Address("79.176.50.1"),
    },
}


class UnknownAttackError(KeyError):
    """Raised when an unsupported attack simulation type is requested."""


def _seed_persona_history(detector, persona):
    """Seed 30+ days of ordinary logins directly into storage history if the persona is brand new."""
    user_id = persona["user_id"]
    with detector.lock:
        if user_id in detector.calculator.histories:
            return
        logins = []
        for day in range(36):
            hour = 9 + (day % 3)
            ts = (_BASE_START + timedelta(days=day)).replace(hour=hour, minute=(day * 7) % 50)
            logins.append(
                LoginEvent(
                    login_id=uuid4(),
                    timestamp=ts,
                    user_id=user_id,
                    city=persona["city"],
                    country=persona["country"],
                    device=persona["device"],
                    browser=persona["browser"],
                    isp=persona["isp"],
                    ip_address=persona["ip"],
                    failed_attempts=0,
                )
            )
        detector.storage.add_history(logins)
        detector.load_history(user_id)


def _next_timestamp(detector, user_id, delta):
    with detector.lock:
        history = detector.calculator.histories.get(user_id)
        if history and history.recent:
            last = history.recent[-1].timestamp
        else:
            last = _BASE_START
    return last + delta


def _fresh_ip(attack_type, offset):
    # Deterministic private/documentation-style IP block per attack simulation.
    octets = {
        "password_guessing": (198, 51, 100),
        "mimic": (203, 0, 113),
        "impossible_travel": (192, 0, 2),
        "slow_attack": (198, 18, 1),
    }[attack_type]
    return IPv4Address(f"{octets[0]}.{octets[1]}.{(octets[2] + offset // 250) % 255}.{(offset % 250) + 1}")


def simulate_attack(detector, attack_type):
    """Generate and score a real simulated attack through detector.process(). Returns ScoredLogin."""
    if attack_type not in ATTACK_TYPES:
        raise UnknownAttackError(f"Unknown attack type '{attack_type}'. Valid types: {sorted(ATTACK_TYPES)}")

    persona = _PERSONAS[attack_type]
    _seed_persona_history(detector, persona)
    user_id = persona["user_id"]
    with detector.lock:
        count = detector.calculator.histories[user_id].login_count

    if attack_type == "password_guessing":
        ts = _next_timestamp(detector, user_id, timedelta(hours=3))
        login = LoginEvent(
            login_id=uuid4(),
            timestamp=ts,
            user_id=user_id,
            city="Unknown",
            country="ZZ",
            device="Unknown",
            browser="Unknown",
            isp="UnknownISP",
            ip_address=_fresh_ip(attack_type, count),
            failed_attempts=25,
        )
        scored, _ = detector.process(login)
        return scored

    if attack_type == "mimic":
        ts = _next_timestamp(detector, user_id, timedelta(days=1)).replace(hour=10, minute=15)
        login = LoginEvent(
            login_id=uuid4(),
            timestamp=ts,
            user_id=user_id,
            city=persona["city"],
            country=persona["country"],
            device=persona["device"],
            browser=persona["browser"],
            isp="ForeignNet",
            ip_address=_fresh_ip(attack_type, count),
            failed_attempts=1,
        )
        scored, _ = detector.process(login)
        return scored

    if attack_type == "known_network":
        ts = _next_timestamp(detector, user_id, timedelta(days=1)).replace(hour=3, minute=30)
        login = LoginEvent(
            login_id=uuid4(),
            timestamp=ts,
            user_id=user_id,
            city=persona["city"],
            country=persona["country"],
            device="New Tablet",
            browser="Firefox",
            isp=persona["isp"],
            ip_address=persona["ip"],  # deliberately known IP
            failed_attempts=0,
        )
        scored, _ = detector.process(login)
        return scored

    if attack_type == "impossible_travel":
        # Anchor a recent normal login first if the last one was from Amsterdam, so travel is genuinely impossible.
        with detector.lock:
            last_city = detector.calculator.histories[user_id].recent[-1].city
        if last_city != persona["city"]:
            anchor_ts = _next_timestamp(detector, user_id, timedelta(days=1)).replace(hour=10, minute=0)
            anchor = LoginEvent(
                login_id=uuid4(),
                timestamp=anchor_ts,
                user_id=user_id,
                city=persona["city"],
                country=persona["country"],
                device=persona["device"],
                browser=persona["browser"],
                isp=persona["isp"],
                ip_address=persona["ip"],
                failed_attempts=0,
            )
            detector.process(anchor)
        ts = _next_timestamp(detector, user_id, timedelta(minutes=15)).astimezone(_NL_TZ)
        login = LoginEvent(
            login_id=uuid4(),
            timestamp=ts,
            user_id=user_id,
            city="Amsterdam",
            country="NL",
            device=persona["device"],
            browser=persona["browser"],
            isp="KPN",
            ip_address=_fresh_ip(attack_type, count),
            failed_attempts=0,
        )
        scored, _ = detector.process(login)
        return scored

    # slow_attack: 3 quiet logins with 2 failed attempts each on 3 consecutive days so failed_7d builds up.
    ip = _fresh_ip(attack_type, count)
    scored = None
    for day_offset in range(3):
        ts = _next_timestamp(detector, user_id, timedelta(days=1)).replace(hour=10, minute=20 + day_offset * 5)
        login = LoginEvent(
            login_id=uuid4(),
            timestamp=ts,
            user_id=user_id,
            city=persona["city"],
            country=persona["country"],
            device=persona["device"],
            browser=persona["browser"],
            isp=persona["isp"],
            ip_address=ip,
            failed_attempts=2,
        )
        scored, _ = detector.process(login)
    return scored
