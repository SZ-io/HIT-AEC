import pandas as pd

from baseline.data import load_data, split_data


def test_number_of_logins_and_attacks():
    df, scenario = load_data()
    assert len(df) == len(scenario) == 1040
    assert df["is_attack"].sum() == 40


def test_split_sizes_and_attacks():
    df, _ = load_data()
    train_df, val_df, test_df = split_data(df)
    assert [len(part) for part in (train_df, val_df, test_df)] == [624, 208, 208]
    assert [part["is_attack"].sum() for part in (train_df, val_df, test_df)] == [24, 8, 8]
    # Every login is in exactly one part.
    assert sorted([*train_df.index, *val_df.index, *test_df.index]) == list(df.index)


def test_same_data_every_time():
    first_df, first_scenario = load_data()
    second_df, second_scenario = load_data()
    pd.testing.assert_frame_equal(first_df, second_df)
    pd.testing.assert_series_equal(first_scenario, second_scenario)


def test_known_login_matches_the_lab():
    # Row numbers and values are from the lab notebook's saved output.
    df, _ = load_data()
    row = df.loc[751]
    assert str(row["timestamp"]) == "2026-10-30 14:11:00"
    assert row["distance_km"] == 1696
    assert row["ip_address"] == "55.64.202.3"
