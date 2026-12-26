from baseline.stability import measure_stability


def test_two_isolation_forest_runs():
    results = measure_stability(if_runs=2, ae_runs=0)
    for name in ["isolation_forest", "unknown_ip_rule"]:
        runs = results["each_run"][name]
        summary = results["summary"][name]
        assert summary["runs"] == len(runs) == 2
        assert all(run["caught"] + run["missed"] == 8 for run in runs)
        assert summary["caught"]["average"] == (runs[0]["caught"] + runs[1]["caught"]) / 2
        assert summary["false_alarms"]["lowest"] <= summary["false_alarms"]["highest"]
