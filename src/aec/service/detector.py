"""Scores one login at a time: features, all models, normalization, decision, explanation, and saving."""

import importlib
import math
from dataclasses import dataclass
from threading import Lock

from features.login_features import FeatureCalculator, calculate_features
from generator.dataset import PARTS, load_part
from models.autoencoder import AutoencoderModel
from models.calibration import CALIBRATION_FILE, ScoreCalibrator
from models.gaussian_mixture import GaussianMixtureModel
from models.isolation_forest import IsolationForestModel
from models.local_outlier_factor import LocalOutlierFactorModel
from service.decision import DECISIONS, THRESHOLDS_FILE, decide, load_thresholds
from service.explain import explain_login
from service.storage import ScoredLogin


class LoginConflict(Exception):
    """The login doesn't fit the logins we already have."""


class LoginNotScorable(Exception):
    """The login has a valid format, but its numbers are too extreme to calculate with."""


@dataclass
class _HistorySnapshot:
    """Minimal pre-login history view used by the explanation module."""

    login_count: int
    ip_uses: dict
    recent: list


def _snapshot_history(history):
    if history is None:
        return None
    return _HistorySnapshot(
        login_count=history.login_count,
        ip_uses=dict(history.ip_uses),
        recent=list(history.recent),
    )


def load_models():
    """Load all trained models saved in models/saved (IF, LOF, GMM, AE, and optionally VAE & Compression)."""
    models = [
        IsolationForestModel.load(),
        LocalOutlierFactorModel.load(),
        GaussianMixtureModel.load(),
        AutoencoderModel.load(),
    ]
    for module_name, class_name in [
        ("models.variational_autoencoder", "VariationalAutoencoderModel"),
        ("models.compression", "CompressionModel"),
    ]:
        try:
            module = importlib.import_module(module_name)
            models.append(getattr(module, class_name).load())
        except (ImportError, FileNotFoundError):
            continue
    return models


def dataset_logins():
    """All the logins of the saved dataset, in time order. The label files are never opened."""
    return [login for part in PARTS for login in load_part(part, with_labels=False)]


def _choose_calibrator(models, thresholds, calibrator):
    if calibrator is not None:
        return calibrator
    for name, threshold in thresholds.items():
        if threshold <= 0:
            raise ValueError(f"a threshold must be above 0, not {threshold} ({name})")
    model_names = {model.name for model in models}
    if CALIBRATION_FILE.exists():
        loaded = ScoreCalibrator.load(CALIBRATION_FILE)
        if model_names.issubset(loaded.references):
            return loaded
    return ScoreCalibrator.from_thresholds(thresholds)


class Detector:
    def __init__(self, storage, models, first_logins=dataset_logins, calibrator=None, decision_thresholds=None):
        """first_logins is a function that returns the history of a new database."""
        self.storage = storage
        self.models = models
        self.thresholds = {model.name: model.threshold for model in models}
        self.calibrator = _choose_calibrator(models, self.thresholds, calibrator)
        if decision_thresholds is not None:
            self.decision_thresholds = dict(decision_thresholds)
        elif THRESHOLDS_FILE.exists() and CALIBRATION_FILE.exists():
            self.decision_thresholds = load_thresholds(THRESHOLDS_FILE)
        else:
            self.decision_thresholds = {"monitor": 0.5, "extra_verification": 0.95, "block": 0.99}
        # Fail fast if thresholds are invalid.
        decide({model.name: 0.5 for model in models}, self.decision_thresholds)

        self.lock = Lock()  # one login at a time, because each one changes the history
        if storage.count()[0] == 0:
            storage.add_history(first_logins())
        self.calculator = FeatureCalculator()
        for user_id in storage.users():
            self.load_history(user_id)

    def process(self, login):
        """Return (ScoredLogin, is it new). A login that we already have returns its saved decision."""
        with self.lock:
            saved = self.find_saved(login)
            if saved:
                return saved, False
            if login.user_id not in self.calculator.histories:
                self.load_history(login.user_id)
            try:
                scored = self.score(login)
                self.storage.add(scored)
            except Exception:
                # The login may already be in the memory, but it was not saved. Forget this user's
                # history, and the next login reads it again from the storage.
                self.calculator.histories.pop(login.user_id, None)
                raise
            return scored, True

    def find_saved(self, login):
        earlier, scored = self.storage.find(login.login_id)
        if earlier is None:
            return None
        if earlier.model_dump_json() != login.model_dump_json():
            raise LoginConflict(f"The login ID {login.login_id} already belongs to a login with other details")
        if scored is None:
            raise LoginConflict(f"The login {login.login_id} is part of the dataset history, so it has no decision")
        return scored

    def score(self, login):
        history = self.calculator.histories.get(login.user_id)
        if history and login.timestamp < history.recent[-1].timestamp:
            last = history.recent[-1].timestamp.isoformat()
            raise LoginConflict(f"The logins of {login.user_id} must be in time order. The last one was at {last}")
        history_before = _snapshot_history(history)
        try:
            features = self.calculator.process(login)
        except OverflowError as error:
            raise LoginNotScorable("timestamp or failed_attempts is too extreme to calculate with") from error
        scores = {}
        for model in self.models:
            item = login if getattr(model, "uses_raw_logins", False) else features
            scores[model.name] = model.score([item])[0]
        if not all(math.isfinite(score) for score in scores.values()):
            raise LoginNotScorable("failed_attempts is too large to calculate with")

        normalized = self.calibrator.normalize_all(scores)
        result = decide(normalized, self.decision_thresholds)
        network_known, reasons, mitre_attack = explain_login(login, features, history_before, result.decision)
        return ScoredLogin(
            login=login,
            scores=scores,
            normalized_scores=normalized,
            risk_score=result.risk_score,
            mean_score=result.mean_score,
            safety_rule_triggered=result.safety_rule_triggered,
            decision=result.decision,
            network_known=network_known,
            reasons=reasons,
            mitre_attack=mitre_attack,
        )

    def load_history(self, user_id):
        """Give the saved logins of one user to the feature code again, so its history is exactly as it was."""
        calculate_features(self.storage.logins_of(user_id), self.calculator)

    def find(self, login_id):
        with self.lock:
            return self.storage.find(login_id)[1]

    def latest(self, limit):
        with self.lock:
            return self.storage.latest(limit)

    def feed(self, limit):
        """Return (counts, the latest logins), both from the same moment. Every decision has a count, also 0."""
        with self.lock:
            return dict.fromkeys(DECISIONS, 0) | self.storage.count_decisions(), self.storage.latest(limit)

    def count(self):
        with self.lock:
            return self.storage.count()
