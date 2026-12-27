"""The shared structure of our models: every model has the actions train, score, save and load.

A model that learns from features inherits from FeatureModel and adds only its own part, in the
four methods at the bottom. See README.md.
"""

import json
from importlib.metadata import version
from pathlib import Path

import numpy as np

from features.login_features import FEATURE_NAMES
from generator.dataset import write_text

SAVED_FOLDER = Path(__file__).parent / "saved"  # one folder per model, committed to GitHub

# One login and a big batch can differ in the last digits. After rounding they give the same score.
SCORE_DIGITS = 6

SHARES = [number for number, name in enumerate(FEATURE_NAMES) if name.endswith("_share")]
SMALLEST_SHARE = 0.005  # half a login out of the user's last 100. The log of 0 doesn't exist.


class FeatureModel:
    """A model that learns harmless logins from their features. A higher score is more suspicious."""

    name = None  # also the name of the saved folder and of the evaluation result
    ignored = ()  # features that this model doesn't use
    libraries = ()  # the libraries that this model needs to give the same scores after loading

    def __init__(self, seed=42, **settings):
        self.settings = {"seed": seed, **settings}
        self.threshold = None  # chosen on validation by the evaluation script
        self.mean = self.scale = None

    def train(self, rows):
        """Learn from the features of harmless logins, in time order."""
        values = self.prepared(rows)
        if len(values) < 2:
            raise ValueError("training needs at least 2 logins")
        self.fit(values)
        return self

    def score(self, rows):
        """Return one score for each login."""
        self.check_trained()
        values = self.prepared(rows)
        if len(values) == 0:
            return []
        return [round(float(score), SCORE_DIGITS) for score in self.raw_scores(self.scaled(values))]

    def save(self, folder, threshold):
        """Save everything that is needed to get the same scores and decisions later."""
        self.check_trained()
        self.threshold = float(threshold)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.save_model(folder)
        info = {
            "name": self.name,
            "settings": self.settings,
            "threshold": self.threshold,
            "features": list(FEATURE_NAMES),
            "ignored": list(self.ignored),
            "scaling": {"mean": self.mean.tolist(), "scale": self.scale.tolist()},
            "versions": library_versions(self.libraries),
        }
        write_text(folder / "info.json", json.dumps(info, indent=2) + "\n")

    @classmethod
    def load(cls, folder=None):
        """Load a saved model. Without a folder, it is the one from GitHub."""
        folder = Path(folder or SAVED_FOLDER / cls.name)
        path = folder / "info.json"
        if not path.exists():
            raise FileNotFoundError(f"There is no saved model in {folder}")
        info = json.loads(path.read_text(encoding="utf-8"))
        if info["name"] != cls.name:
            raise ValueError(f"{folder} has the model {info['name']}, not {cls.name}")
        if info["features"] != list(FEATURE_NAMES):
            raise ValueError(f"{cls.name} was trained on other features. Train it again.")
        installed = library_versions(cls.libraries)
        if info["versions"] != installed:
            raise ValueError(
                f"{cls.name} was saved with {info['versions']}, but {installed} is installed. "
                "Install requirements.txt, or train the model again."
            )
        model = cls(**info["settings"])
        model.threshold = info["threshold"]
        model.mean = np.array(info["scaling"]["mean"])
        model.scale = np.array(info["scaling"]["scale"])
        model.load_model(folder)
        return model

    def prepared(self, rows):
        """Check the features, turn the shares into rarity, and remove what this model doesn't use."""
        values = with_rarity(check_features(rows))
        return np.delete(values, [FEATURE_NAMES.index(name) for name in self.ignored], axis=1)

    def check_trained(self):
        if self.mean is None:
            raise ValueError(f"{self.name} is not trained yet")

    def fit_scaling(self, values):
        """After scaling, every feature has an average of 0 and a similar spread."""
        self.mean = values.mean(axis=0)
        spread = values.std(axis=0)
        self.scale = np.where(spread > 0, spread, 1)  # a feature that never changes stays as it is

    def scaled(self, values):
        return (values - self.mean) / self.scale

    # Every model writes these four.

    def fit(self, values):
        """Call fit_scaling, and then train on the scaled values."""
        raise NotImplementedError

    def raw_scores(self, scaled):
        raise NotImplementedError

    def save_model(self, folder):
        raise NotImplementedError

    def load_model(self, folder):
        raise NotImplementedError


def with_rarity(values):
    """Turn every share into its rarity, the negative log, so that a very rare value stands out.

    A share of 1 becomes 0, 0.1 becomes 2.3, and a value the user never had becomes 5.3.
    """
    values = values.copy()
    values[:, SHARES] = -np.log(np.maximum(values[:, SHARES], SMALLEST_SHARE))
    return values


def check_features(rows):
    """Return the features as a table of numbers, or raise a ValueError that explains what is wrong."""
    for row in rows:
        names = getattr(row, "_fields", None)
        if names is None:
            raise ValueError("every login must be a LoginFeatures, from features.login_features")
        if names != FEATURE_NAMES:
            missing = [name for name in FEATURE_NAMES if name not in names]
            unknown = [name for name in names if name not in FEATURE_NAMES]
            raise ValueError(f"wrong features. Missing: {missing}, unknown: {unknown}. The order must be {FEATURE_NAMES}")
        for name, value in zip(names, row):
            if isinstance(value, (bool, str)) or not is_finite_number(value):
                raise ValueError(f"{name} must be a normal number, not {value!r}")
    return np.array(rows, dtype="float64").reshape(-1, len(FEATURE_NAMES))


def is_finite_number(value):
    try:
        return bool(np.isfinite(value))
    except TypeError:
        return False


def library_versions(libraries):
    # On Linux, PyTorch adds "+cpu" to its version. It is the same version, so we remove it.
    return {library: version(library).split("+")[0] for library in libraries}
