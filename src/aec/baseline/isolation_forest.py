"""Lab 2 Model A: Isolation Forest. Copied from the lab notebook with the same settings."""
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from baseline.data import SEED, categorical_cols, numeric_cols


def run_isolation_forest(train_df, test_df, seed=SEED):
    """Fit on train and return a 0/1 prediction for each test login (1 = attack)."""
    if_preprocessor = ColumnTransformer(transformers=[
        ("num", StandardScaler(), numeric_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_cols),
    ])
    X_if_train = if_preprocessor.fit_transform(train_df[numeric_cols + categorical_cols])
    X_if_test = if_preprocessor.transform(test_df[numeric_cols + categorical_cols])

    iso = IsolationForest(
        n_estimators=300,
        contamination=float(train_df["is_attack"].mean()),
        random_state=seed,
        n_jobs=-1
    )
    iso.fit(X_if_train)
    return (iso.predict(X_if_test) == -1).astype(int)
