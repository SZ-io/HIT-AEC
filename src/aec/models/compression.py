"""Compression model: scores how poorly a raw login compresses against a user's harmless history.

Uses pure Python stdlib zlib (zero external dependencies) and operates directly on LoginEvent
objects rather than the 12 shared features. Never reads ground-truth labels.
"""

import json
import zlib
from collections import defaultdict
from pathlib import Path

from generator.dataset import write_text
from models.base import SAVED_FOLDER, SCORE_DIGITS

CORPUS_FILE = "corpus.json"
MAX_USER_HISTORY = 100
MAX_GLOBAL_HISTORY = 200
COMPRESSION_LEVEL = 6


def _failed_bucket(failed_attempts):
    if failed_attempts == 0:
        return "f0"
    if failed_attempts <= 2:
        return "f1_2"
    if failed_attempts <= 5:
        return "f3_5"
    return "f6p"


def format_login(login):
    """Canonical compact text representation of a raw LoginEvent (never uses labels or login_id)."""
    ip_text = str(login.ip_address)
    subnet = ".".join(ip_text.split(".")[:3]) if "." in ip_text else ip_text.split(":")[0]
    hour_bucket = login.timestamp.hour // 2
    weekday = login.timestamp.weekday()
    return (
        f"u={login.user_id}|c={login.city}|k={login.country}|"
        f"d={login.device}|b={login.browser}|i={login.isp}|"
        f"s={subnet}|ip={ip_text}|h={hour_bucket}|w={weekday}|"
        f"f={_failed_bucket(login.failed_attempts)}"
    )


def _compress_size(data_bytes):
    return len(zlib.compress(data_bytes, level=COMPRESSION_LEVEL))


class CompressionModel:
    """Scores logins by normalized compression delta (NCD-inspired) against compressed history."""

    name = "compression"
    uses_raw_logins = True
    libraries = ()

    def __init__(self, max_user_history=MAX_USER_HISTORY, level=COMPRESSION_LEVEL, seed=42):
        self.settings = {"seed": seed, "max_user_history": max_user_history, "level": level}
        self.threshold = None
        self.user_corpus = None
        self.global_corpus = None
        self._user_base = {}
        self._user_base_len = {}
        self._global_base = b""
        self._global_base_len = 0

    def train(self, logins):
        """Learn harmless raw LoginEvents in time order."""
        if len(logins) < 2:
            raise ValueError("training needs at least 2 logins")
        grouped = defaultdict(list)
        all_lines = []
        limit = self.settings["max_user_history"]
        for login in logins:
            line = format_login(login)
            grouped[login.user_id].append(line)
            if len(grouped[login.user_id]) > limit:
                grouped[login.user_id] = grouped[login.user_id][-limit:]
            all_lines.append(line)
        self.user_corpus = dict(grouped)
        self.global_corpus = all_lines[-MAX_GLOBAL_HISTORY:]
        self._build_cache()
        return self

    def _build_cache(self):
        level = self.settings["level"]
        self._user_base = {}
        self._user_base_len = {}
        for user_id, lines in self.user_corpus.items():
            blob = ("\n".join(lines) + "\n").encode("utf-8")
            self._user_base[user_id] = blob
            self._user_base_len[user_id] = len(zlib.compress(blob, level=level))
        self._global_base = ("\n".join(self.global_corpus) + "\n").encode("utf-8")
        self._global_base_len = len(zlib.compress(self._global_base, level=level))

    def score(self, logins):
        """Return one normalized compression score per raw LoginEvent (higher = more unusual)."""
        if self.user_corpus is None:
            raise ValueError(f"{self.name} is not trained yet")
        if len(logins) == 0:
            return []
        level = self.settings["level"]
        scores = []
        for login in logins:
            line_bytes = format_login(login).encode("utf-8")
            solo_len = max(len(zlib.compress(line_bytes, level=level)), 1)
            base = self._user_base.get(login.user_id, self._global_base)
            base_len = self._user_base_len.get(login.user_id, self._global_base_len)
            joint_len = len(zlib.compress(base + line_bytes, level=level))
            ratio = (joint_len - base_len) / solo_len
            scores.append(round(float(ratio), SCORE_DIGITS))
        return scores

    def save(self, folder, threshold):
        if self.user_corpus is None:
            raise ValueError(f"{self.name} is not trained yet")
        self.threshold = float(threshold)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        corpus = {"users": self.user_corpus, "global": self.global_corpus}
        write_text(folder / CORPUS_FILE, json.dumps(corpus, indent=2) + "\n")
        info = {
            "name": self.name,
            "settings": self.settings,
            "threshold": self.threshold,
            "uses_raw_logins": True,
            "versions": {},
        }
        write_text(folder / "info.json", json.dumps(info, indent=2) + "\n")

    @classmethod
    def load(cls, folder=None):
        folder = Path(folder or SAVED_FOLDER / cls.name)
        info_path = folder / "info.json"
        if not info_path.exists():
            raise FileNotFoundError(f"There is no saved model in {folder}")
        info = json.loads(info_path.read_text(encoding="utf-8"))
        if info["name"] != cls.name:
            raise ValueError(f"{folder} has the model {info['name']}, not {cls.name}")
        corpus = json.loads((folder / CORPUS_FILE).read_text(encoding="utf-8"))
        model = cls(**info["settings"])
        model.threshold = info["threshold"]
        model.user_corpus = corpus["users"]
        model.global_corpus = corpus["global"]
        model._build_cache()
        return model
