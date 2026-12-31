"""Fast unit tests for Milestone 7 evaluation helpers (never opens the test split)."""

import json
from datetime import datetime, timedelta
from ipaddress import IPv4Address
from uuid import UUID

from evaluation.ablation import STAGES, build_ablation
from evaluation.final_test import _decision_breakdown, _stat_block
from evaluation.friction_speed import _summary_stats, aggregate_friction
from evaluation.unseen_attacks import evaluate_unseen
from generator.attacks import ATTACK_COUNTS
from login_event import LoginEvent, LoginLabel
from service.decision import DECISIONS


def _fake_summary():
    def block(val):
        return {"mean": val, "min": val - 1.0, "max": val + 1.0, "values": [val]}

    methods = {}
    for idx, (key, _, _) in enumerate(STAGES):
        methods[key] = {
            "attacks_caught_percent": block(30.0 + idx * 3.0),
            "false_alarms_percent": block(0.8),
            "roc_auc": block(0.75 + idx * 0.03),
            "attacks_caught_by_type": {at: {"percent": block(20.0 + idx)} for at in ATTACK_COUNTS},
        }
    return {"seeds": [42, 43], "methods": methods}


def test_build_ablation_calculates_step_deltas():
    ablation = build_ablation(_fake_summary())
    assert len(ablation["stages"]) == len(STAGES)
    assert ablation["stages"][0]["delta_caught_pp_from_previous"] == 0.0
    assert ablation["stages"][1]["delta_caught_pp_from_previous"] == 3.0
    assert ablation["stages"][-1]["delta_auc_from_previous"] == 0.03


def test_stat_block_and_summary_stats():
    stats = _stat_block([10.0, 20.0, 30.0])
    assert stats["mean"] == 20.0
    assert stats["min"] == 10.0
    assert stats["max"] == 30.0

    lat = _summary_stats([1.0, 2.0, 3.0, 4.0, 10.0])
    assert lat["count"] == 5
    assert lat["mean_ms"] == 4.0
    assert lat["median_ms"] == 3.0
    assert lat["p95_ms"] == 10.0


def test_decision_breakdown_groups_harmless_and_attacks():
    start = datetime.fromisoformat("2026-04-01T10:00:00+02:00")
    pairs = []
    scores = {}
    triggers = []
    specs = [
        (False, "normal", None, 0.2, False),
        (False, "regular_trip", None, 0.9, False),
        (False, "business_trip", None, 0.97, False),
        (True, "impossible_travel", "impossible_travel", 0.995, True),
    ]
    for i, (is_atk, scenario, atk_type, risk, trig) in enumerate(specs):
        uid = UUID(int=i + 1)
        login = LoginEvent(
            login_id=uid,
            timestamp=start + timedelta(hours=i),
            user_id="u1",
            city="Tel Aviv",
            country="IL",
            device="Laptop",
            browser="Chrome",
            isp="Bezeq",
            ip_address=IPv4Address("79.176.0.1"),
            failed_attempts=0,
        )
        label = LoginLabel(login_id=uid, scenario=scenario, is_attack=is_atk, attack_type=atk_type)
        pairs.append((login, label))
        scores[str(uid)] = risk
        triggers.append(trig)

    thresholds = {"monitor": 0.85, "extra_verification": 0.95, "block": 0.99}
    out = _decision_breakdown(pairs, scores, triggers, thresholds)
    assert out["by_decision_overall"]["harmless"] == {
        "allow": 1, "monitor": 1, "extra_verification": 1, "block": 0
    }
    assert out["by_harmless_type"]["normal"]["allow"] == 1
    assert out["by_harmless_type"]["normal"]["monitor"] == 1  # regular_trip folds into normal
    assert out["by_harmless_type"]["business_trip"]["extra_verification"] == 1
    assert out["by_attack_type"]["impossible_travel"]["block"] == 1
    assert out["safety_rule_triggers"] == {"harmless": 0, "harmless_total": 3, "attacks": 1, "attacks_total": 1}


def test_aggregate_friction_averages_across_seeds(tmp_path):
    for seed, allow_h in [(42, 950), (43, 960)]:
        seed_dir = tmp_path / f"seed_{seed}"
        seed_dir.mkdir()
        payload = {
            "by_decision_overall": {
                "harmless": {"allow": allow_h, "monitor": 30, "extra_verification": 15, "block": 5},
                "attacks": {"allow": 40, "monitor": 60, "extra_verification": 30, "block": 70},
            },
            "by_harmless_type": {
                k: dict.fromkeys(DECISIONS, 0) | {"allow": 10}
                for k in ["normal", "business_trip", "new_device", "late_work", "forgotten_password"]
            },
            "by_attack_type": {
                k: dict.fromkeys(DECISIONS, 0) | {"block": 10}
                for k in ATTACK_COUNTS
            },
        }
        (seed_dir / "decision_levels_test.json").write_text(json.dumps(payload), encoding="utf-8")

    agg = aggregate_friction(tmp_path, seeds=[42, 43])
    assert agg["overall"]["harmless"]["mean_count"]["allow"] == 955.0
    assert agg["overall"]["attacks"]["mean_percent"]["block"] == 35.0


def test_evaluate_unseen_selects_best_without_held_out(tmp_path):
    attack_types = list(ATTACK_COUNTS)
    model_names = [
        "isolation_forest",
        "local_outlier_factor",
        "gaussian_mixture",
        "autoencoder",
        "variational_autoencoder",
        "compression",
    ]
    for name in [*model_names, "combined_average", "combined_safety_rule", "at_least_two_rules"]:
        (tmp_path / f"{name}_validation.json").write_text(json.dumps({"threshold": 0.5}), encoding="utf-8")

    start = datetime.fromisoformat("2026-04-01T10:00:00+02:00")
    val_pairs, test_pairs = [], []
    val_maps = {n: {} for n in [*model_names, "combined_average", "combined_safety_rule", "at_least_two_rules"]}
    test_maps = {n: {} for n in [*model_names, "combined_average", "combined_safety_rule", "at_least_two_rules"]}

    for idx, at in enumerate(attack_types):
        uid_v = UUID(int=100 + idx)
        uid_t = UUID(int=200 + idx)
        lv = LoginEvent(
            login_id=uid_v, timestamp=start + timedelta(hours=idx), user_id="u1",
            city="Haifa", country="IL", device="Laptop", browser="Chrome",
            isp="Bezeq", ip_address=IPv4Address("79.176.0.2"), failed_attempts=0,
        )
        lt = LoginEvent(
            login_id=uid_t, timestamp=start + timedelta(days=1, hours=idx), user_id="u1",
            city="Haifa", country="IL", device="Laptop", browser="Chrome",
            isp="Bezeq", ip_address=IPv4Address("79.176.0.2"), failed_attempts=0,
        )
        val_pairs.append((lv, LoginLabel(login_id=uid_v, scenario=at, is_attack=True, attack_type=at)))
        test_pairs.append((lt, LoginLabel(login_id=uid_t, scenario=at, is_attack=True, attack_type=at)))
        for name in val_maps:
            val_maps[name][str(uid_v)] = 0.9 if name == "autoencoder" else 0.1
            test_maps[name][str(uid_t)] = 0.9 if name in ("autoencoder", "combined_safety_rule") else 0.1

    out = evaluate_unseen(tmp_path, val_pairs, test_pairs, val_maps, test_maps)
    assert len(out["rows"]) == len(attack_types)
    assert all(r["best_single_model_on_other_4_val"] == "autoencoder" for r in out["rows"])
    assert out["average_percent"]["combined_safety_rule"] == 100.0
    assert out["average_percent"]["combined_average"] == 0.0
