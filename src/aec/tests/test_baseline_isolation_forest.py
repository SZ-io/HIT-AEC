from baseline.data import load_data, split_data
from baseline.isolation_forest import run_isolation_forest
from baseline.run import count_results


def test_isolation_forest_gives_the_lab_result():
    df, _ = load_data()
    train_df, _, test_df = split_data(df)
    results = count_results(test_df["is_attack"].to_numpy(), run_isolation_forest(train_df, test_df))
    assert results["caught"] == 5
    assert results["false_alarms"] == 7
