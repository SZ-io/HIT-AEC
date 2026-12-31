"""Fast unit tests for Milestone 5: calibration, combination, safety rule, 4 levels, and explanations."""

import math

import pytest

from features.login_features import FeatureCalculator
from models.calibration import ScoreCalibrator, fit_calibrator
from models.training import example_logins
from service.decision import DECISIONS, combine_scores, decide, validate_thresholds
from service.detector import _snapshot_history
from service.explain import BRUTE_FORCE, NO_TECHNIQUE, VALID_ACCOUNTS, explain_login


def test_calibrator_maps_negative_and_extreme_scores_to_0_1():
    calibrator = fit_calibrator({"gaussian_mixture": [-10.0, -5.0, 0.0, 5.0, 10.0]})
    assert calibrator.normalize("gaussian_mixture", -20.0) == 0.0
    assert calibrator.normalize("gaussian_mixture", -10.0) == 0.0
    low = calibrator.normalize("gaussian_mixture", -5.0)
    mid = calibrator.normalize("gaussian_mixture", 0.0)
    high = calibrator.normalize("gaussian_mixture", 10.0)
    extreme = calibrator.normalize("gaussian_mixture", 100.0)
    assert 0.0 < low < mid < high < extreme <= 1.0


def test_calibrator_save_and_load_round_trip(tmp_path):
    original = fit_calibrator({"m": [-2.0, 0.0, 1.0, 4.0]})
    path = tmp_path / "cal.json"
    original.save(path)
    loaded = ScoreCalibrator.load(path)
    assert loaded.normalize("m", 0.5) == original.normalize("m", 0.5)
    assert loaded.normalize("m", 10.0) == original.normalize("m", 10.0)


def test_calibrator_rejects_non_finite_scores():
    calibrator = fit_calibrator({"m": [0.0, 1.0]})
    with pytest.raises(ValueError, match="non-finite"):
        calibrator.normalize("m", math.nan)


def test_safety_rule_requires_two_different_families():
    # Both isolation_forest and gaussian_mixture are in the "classical" family -> safety rule does NOT trigger.
    risk, mean, triggered = combine_scores(
        {"isolation_forest": 0.998, "gaussian_mixture": 0.995, "autoencoder": 0.20, "compression": 0.20}
    )
    assert triggered is False
    assert risk == mean

    # One classical + one neural > 0.99 -> safety rule DOES trigger!
    risk2, mean2, triggered2 = combine_scores(
        {"isolation_forest": 0.998, "gaussian_mixture": 0.20, "autoencoder": 0.992, "compression": 0.20}
    )
    assert triggered2 is True
    assert risk2 == pytest.approx(0.992, abs=1e-6)
    assert risk2 > mean2


def test_validate_thresholds_enforces_strict_order():
    with pytest.raises(ValueError, match="thresholds must satisfy"):
        validate_thresholds({"monitor": 0.9, "extra_verification": 0.8, "block": 0.95})


def test_four_decision_levels_cover_allow_monitor_verify_block():
    thresholds = {"monitor": 0.60, "extra_verification": 0.80, "block": 0.93}
    got = [
        decide({"m": 0.2}, thresholds).decision,
        decide({"m": 0.7}, thresholds).decision,
        decide({"m": 0.85}, thresholds).decision,
        decide({"m": 0.95}, thresholds).decision,
    ]
    assert got == DECISIONS


def test_explain_login_network_known_reasons_and_mitre():
    logins = example_logins()
    calc = FeatureCalculator()
    for login in logins[:41]:
        calc.process(login)

    # Normal login on known IP
    normal = logins[41]
    hist_normal = _snapshot_history(calc.histories["example_user"])
    normal_features = calc.process(normal)
    known, reasons, mitre = explain_login(normal, normal_features, hist_normal, "allow")
    assert known is True
    assert any("Known network" == r.text for r in reasons)
    assert mitre == NO_TECHNIQUE

    # Unusual login with new IP and iPad (0 failed attempts, before the brute login) -> T1078 Valid Accounts
    valid = logins[42]
    hist_valid = _snapshot_history(calc.histories["example_user"])
    valid_features = calc.process(valid)
    known_v, reasons_v, mitre_v = explain_login(valid, valid_features, hist_valid, "extra_verification")
    assert known_v is False
    assert any("New network address" == r.text for r in reasons_v)
    assert mitre_v == VALID_ACCOUNTS

    # Unusual login with new IP and 6 failed attempts -> T1110 Brute Force
    brute = logins[43]
    hist_brute = _snapshot_history(calc.histories["example_user"])
    brute_features = calc.process(brute)
    known_b, reasons_b, mitre_b = explain_login(brute, brute_features, hist_brute, "block")
    assert known_b is False
    assert any(r.impact > 0 for r in reasons_b)
    assert mitre_b == BRUTE_FORCE
