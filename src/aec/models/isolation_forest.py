"""Isolation Forest: random trees split the logins, and an unusual login is separated after fewer splits."""

import joblib
from sklearn.ensemble import IsolationForest

from models.base import FeatureModel

FILE = "model.joblib"


class IsolationForestModel(FeatureModel):
    name = "isolation_forest"
    # An attacker's failed attempts stay here for days, and made the real user look suspicious. See README.md.
    ignored = ("failed_24h", "failed_7d")
    libraries = ("scikit-learn", "numpy")

    def __init__(self, trees=300, logins_per_tree=256, features_per_tree=1.0, seed=42):
        """features_per_tree is a share, so 0.5 is half of the features."""
        super().__init__(
            seed=seed, trees=trees, logins_per_tree=logins_per_tree, features_per_tree=features_per_tree
        )

    def fit(self, values):
        self.fit_scaling(values)
        self.forest = IsolationForest(
            n_estimators=self.settings["trees"],
            max_samples=min(self.settings["logins_per_tree"], len(values)),
            max_features=self.settings["features_per_tree"],
            random_state=self.settings["seed"],
        )
        self.forest.fit(self.scaled(values))

    def raw_scores(self, scaled):
        # scikit-learn gives low numbers to unusual logins. We need the opposite.
        return -self.forest.score_samples(scaled)

    def save_model(self, folder):
        joblib.dump(self.forest, folder / FILE, compress=3)

    def load_model(self, folder):
        self.forest = joblib.load(folder / FILE)
