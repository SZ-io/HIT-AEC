"""Scores one login at a time: features, both models, decision, and saving. It never trains."""

import math
from threading import Lock

from features.login_features import FeatureCalculator, calculate_features
from generator.dataset import PARTS, load_part
from models.autoencoder import AutoencoderModel
from models.isolation_forest import IsolationForestModel
from service.decision import DECISIONS, decide
from service.storage import ScoredLogin


class LoginConflict(Exception):
    """The login doesn't fit the logins we already have."""


class LoginNotScorable(Exception):
    """The login has a valid format, but its numbers are too extreme to calculate with."""


def load_models():
    return [IsolationForestModel.load(), AutoencoderModel.load()]


def dataset_logins():
    """All the logins of the saved dataset, in time order. The label files are never opened."""
    return [login for part in PARTS for login in load_part(part, with_labels=False)]


class Detector:
    def __init__(self, storage, models, first_logins=dataset_logins):
        """first_logins is a function that returns the history of a new database."""
        self.storage = storage
        self.models = models
        self.thresholds = {model.name: model.threshold for model in models}
        decide(self.thresholds, self.thresholds)  # a threshold that can't be used stops here, not at the first login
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
        try:
            features = self.calculator.process(login)
        except OverflowError as error:
            raise LoginNotScorable("timestamp or failed_attempts is too extreme to calculate with") from error
        scores = {model.name: model.score([features])[0] for model in self.models}
        if not all(math.isfinite(score) for score in scores.values()):
            raise LoginNotScorable("failed_attempts is too large to calculate with")
        risk_score, decision = decide(scores, self.thresholds)
        return ScoredLogin(login=login, scores=scores, risk_score=risk_score, decision=decision)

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
