"""Local Outlier Factor: compares each login's local density with the density of its neighbors."""

import joblib
from sklearn.neighbors import LocalOutlierFactor

from models.base import FeatureModel

FILE = "model.joblib"


class LocalOutlierFactorModel(FeatureModel):
    name = "local_outlier_factor"
    libraries = ("scikit-learn", "numpy")

    def __init__(self, neighbors=20, seed=42):
        super().__init__(seed=seed, neighbors=neighbors)

    def fit(self, values):
        self.fit_scaling(values)
        self.lof = LocalOutlierFactor(
            n_neighbors=min(self.settings["neighbors"], len(values) - 1),
            novelty=True,
        )
        self.lof.fit(self.scaled(values))

    def raw_scores(self, scaled):
        # scikit-learn gives low numbers to unusual logins. We need the opposite.
        return -self.lof.score_samples(scaled)

    def save_model(self, folder):
        joblib.dump(self.lof, folder / FILE, compress=3)

    def load_model(self, folder):
        self.lof = joblib.load(folder / FILE)
