"""Plain-English explanations and MITRE ATT&CK mapping for every scored login.

Uses ONLY live login attributes, computed features, pre-login history, and the service decision.
Never reads ground-truth attack labels or scenarios.
"""

from pydantic import BaseModel

VALID_ACCOUNTS = "T1078 Valid Accounts"
BRUTE_FORCE = "T1110 Brute Force"
NO_TECHNIQUE = "No technique matched"

MAX_REASONS = 4


class ExplanationReason(BaseModel):
    """One plain-English factor that raised (impact > 0) or lowered (impact < 0) risk."""

    text: str
    impact: int


def is_known_network(login, history_before):
    """Return True if this user has logged in from this exact IP address before."""
    if history_before is None:
        return False
    return history_before.ip_uses.get(login.ip_address, 0) > 0


def map_mitre_attack(features, decision):
    """Map an alert strictly from live features and decision — never from labels."""
    if decision == "allow":
        return NO_TECHNIQUE
    if features.failed_now >= 3 or features.failed_24h >= 4 or features.failed_7d >= 5:
        return BRUTE_FORCE
    return VALID_ACCOUNTS


def _candidate_reasons(login, features, history_before, network_known):
    """Collect risk-raising and risk-lowering plain-English signals."""
    has_history = history_before is not None and history_before.login_count > 0
    seen_countries = {e.country for e in history_before.recent} if has_history else set()
    city_changed = has_history and history_before.recent[-1].city != login.city

    raising = []
    lowering = []

    # Travel speed
    if features.travel_speed_kmh >= 800:
        raising.append(ExplanationReason(text="Too far from the last login", impact=95))
    elif features.travel_speed_kmh >= 120:
        raising.append(ExplanationReason(text="Unusually fast travel since last login", impact=65))
    elif city_changed and 0 < features.travel_speed_kmh < 120:
        lowering.append(ExplanationReason(text="Travel time is possible", impact=-45))

    # Failed attempts
    failed_now = int(round(features.failed_now))
    if failed_now >= 4:
        impact = min(98, 72 + failed_now * 2)
        raising.append(ExplanationReason(text=f"{failed_now} failed attempts before login", impact=impact))
    elif failed_now >= 1:
        word = "attempt" if failed_now == 1 else "attempts"
        raising.append(ExplanationReason(text=f"{failed_now} failed {word} first", impact=45 + failed_now * 8))

    if features.failed_7d >= 4 and failed_now < 4:
        raising.append(ExplanationReason(text="Failed attempts spread over recent days", impact=75))

    # Country, network, device, provider, city, combination, hour
    if has_history and login.country not in seen_countries:
        raising.append(ExplanationReason(text="New country for this user", impact=85))

    if has_history:
        if not network_known:
            raising.append(ExplanationReason(text="New network address", impact=80))
        else:
            lowering.append(ExplanationReason(text="Known network", impact=-60))

        if features.device_share == 0:
            raising.append(ExplanationReason(text="Device not seen before", impact=80))
        elif features.device_share >= 0.25:
            lowering.append(ExplanationReason(text="Usual device", impact=-45))

        if features.city_share == 0:
            raising.append(ExplanationReason(text="New city for this user", impact=65))
        elif features.city_share >= 0.25:
            lowering.append(ExplanationReason(text="Usual city", impact=-40))

        if features.provider_share == 0:
            raising.append(ExplanationReason(text="New internet provider", impact=65))

        if features.combination_share == 0 and features.device_share > 0 and features.city_share > 0:
            raising.append(ExplanationReason(text="Rare combination of details", impact=60))

        if features.hour_share < 0.05:
            raising.append(ExplanationReason(text="Unusual hour for this user", impact=60))
        elif features.hour_share >= 0.25:
            lowering.append(ExplanationReason(text="Usual hour", impact=-35))
    else:
        lowering.append(ExplanationReason(text="First login on record", impact=-30))

    raising.sort(key=lambda r: r.impact, reverse=True)
    lowering.sort(key=lambda r: r.impact)  # most negative first
    return raising, lowering


def explain_login(login, features, history_before, decision):
    """Return (network_known, reasons, mitre_attack) for a scored login."""
    network_known = is_known_network(login, history_before)
    raising, lowering = _candidate_reasons(login, features, history_before, network_known)

    if decision == "allow":
        reasons = lowering[:3] + raising[:1]
    else:
        kept_raising = raising[:3]
        kept_lowering = lowering[: MAX_REASONS - len(kept_raising)]
        reasons = kept_raising + kept_lowering

    if not reasons:
        reasons = [ExplanationReason(text="Typical login pattern", impact=-30)]

    mitre_attack = map_mitre_attack(features, decision)
    return network_known, reasons, mitre_attack
