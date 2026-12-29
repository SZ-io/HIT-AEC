"""Gaussian Mixture: models harmless logins as overlapping bell curves and flags low-probability logins."""

import joblib
from sklearn.mixture import GaussianMixture

from models.base import FeatureModel

FILE = "model.joblib"


class GaussianMixtureModel(FeatureModel):
    name = "gaussian_mixture"
    libraries = ("scikit-learn", "numpy")

    def __init__(self, components=5, covariance_type="full", reg_covar=1e-4, n_init=3, seed=42):
        super().__init__(
            seed=seed,
            components=components,
            covariance_type=covariance_type,
            reg_covar=reg_covar,
            n_init=n_init,
        )

    def fit(self, values):
        self.fit_scaling(values)
        self.gmm = GaussianMixture(
            n_components=min(self.settings["components"], len(values)),
            covariance_type=self.settings["covariance_type"],
            reg_covar=self.settings["reg_covar"],
            n_init=self.settings["n_init"],
            random_state=self.settings["seed"],
        )
        self.gmm.fit(self.scaled(values))

    def raw_scores(self, scaled):
        # scikit-learn gives low log-likelihood to unusual logins. We need the opposite.
        return -self.gmm.score_samples(scaled)

    def save_model(self, folder):
        joblib.dump(self.gmm, folder / FILE, compress=3)

    def load_model(self, folder):
        self.gmm = joblib.load(folder / FILE)
