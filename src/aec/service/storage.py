"""Saves the logins and their decisions in one SQLite file."""

import json
import sqlite3
from pathlib import Path

from pydantic import BaseModel, Field

from login_event import LoginEvent
from service.explain import NO_TECHNIQUE, ExplanationReason

# SQLite keeps this number inside the file. It tells our database from any other file.
OUR_DATABASE = 0x41454331  # "AEC1"

# number is the order in which the logins arrived.
# The logins of the dataset are only history, so they have no scores, risk score or decision.
TABLE = """
CREATE TABLE IF NOT EXISTS logins (
    number INTEGER PRIMARY KEY,
    login_id TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL,
    login TEXT NOT NULL,
    scores TEXT,
    risk_score REAL,
    decision TEXT,
    details TEXT
);
CREATE INDEX IF NOT EXISTS logins_of_user ON logins (user_id);
"""


class StorageError(Exception):
    """The database file can't be used. The message explains why."""


class ScoredLogin(BaseModel):
    """A login with the answer of the service."""

    login: LoginEvent
    scores: dict[str, float]  # {model name: raw score}
    normalized_scores: dict[str, float] = Field(default_factory=dict)  # {model name: 0-1 score}
    risk_score: float  # from 0 to 1
    mean_score: float = 0.0  # average normalized score before the safety rule
    safety_rule_triggered: bool = False
    decision: str
    network_known: bool = False
    reasons: list[ExplanationReason] = Field(default_factory=list)
    mitre_attack: str = NO_TECHNIQUE


class Storage:
    """One open database. No other program can use the file until it is closed."""

    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = open_database(path)

    def close(self):
        self.connection.close()

    def add_history(self, logins):
        """Save logins that have no decision. If something fails, none of them are saved."""
        rows = [(str(login.login_id), login.user_id, login.model_dump_json()) for login in logins]
        with self.connection:
            self.connection.executemany("INSERT INTO logins (login_id, user_id, login) VALUES (?, ?, ?)", rows)

    def add(self, scored):
        login = scored.login
        details = {
            "normalized_scores": scored.normalized_scores,
            "mean_score": scored.mean_score,
            "safety_rule_triggered": scored.safety_rule_triggered,
            "network_known": scored.network_known,
            "reasons": [r.model_dump() for r in scored.reasons],
            "mitre_attack": scored.mitre_attack,
        }
        with self.connection:
            self.connection.execute(
                "INSERT INTO logins (login_id, user_id, login, scores, risk_score, decision, details) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(login.login_id), login.user_id, login.model_dump_json(),
                    json.dumps(scored.scores), scored.risk_score, scored.decision, json.dumps(details),
                ),
            )  # fmt: skip

    def find(self, login_id):
        """Return (login, its ScoredLogin). The second is None for a dataset login, and both if there is no such login."""
        row = self.connection.execute(
            "SELECT login, scores, risk_score, decision, details FROM logins WHERE login_id = ?", (str(login_id),)
        ).fetchone()
        if row is None:
            return None, None
        return LoginEvent.model_validate_json(row[0]), None if row[3] is None else to_scored(row)

    def latest(self, limit):
        """The last scored logins, newest first."""
        rows = self.connection.execute(
            "SELECT login, scores, risk_score, decision, details FROM logins "
            "WHERE decision IS NOT NULL ORDER BY number DESC LIMIT ?",
            (limit,),
        )
        return [to_scored(row) for row in rows]

    def users(self):
        return [user_id for (user_id,) in self.connection.execute("SELECT DISTINCT user_id FROM logins")]

    def logins_of(self, user_id):
        """All the logins of one user, in the order they arrived. The feature code reads its history from here."""
        rows = self.connection.execute("SELECT login FROM logins WHERE user_id = ? ORDER BY number", (user_id,))
        return [LoginEvent.model_validate_json(login) for (login,) in rows]

    def count(self):
        """Return (all logins, scored logins)."""
        return self.connection.execute("SELECT COUNT(*), COUNT(decision) FROM logins").fetchone()

    def count_decisions(self):
        """Return {decision: how many logins got it}. Decisions that no login got are missing."""
        return dict(
            self.connection.execute(
                "SELECT decision, COUNT(*) FROM logins WHERE decision IS NOT NULL GROUP BY decision"
            )
        )


def to_scored(row):
    login, scores, risk_score, decision, raw_details = row
    details = json.loads(raw_details) if raw_details else {}
    return ScoredLogin(
        login=LoginEvent.model_validate_json(login),
        scores=json.loads(scores),
        normalized_scores=details.get("normalized_scores", {}),
        risk_score=risk_score,
        mean_score=details.get("mean_score", risk_score),
        safety_rule_triggered=details.get("safety_rule_triggered", False),
        decision=decision,
        network_known=details.get("network_known", False),
        reasons=[ExplanationReason(**r) for r in details.get("reasons", [])],
        mitre_attack=details.get("mitre_attack", NO_TECHNIQUE),
    )


def open_database(path):
    """Open our database, or create it. Any other file gives an error and stays as it is."""
    try:
        # The web service answers from several threads. The detector lets only one in at a time.
        connection = sqlite3.connect(path, timeout=1, check_same_thread=False)
    except sqlite3.Error as error:
        raise StorageError(f"Can't open {path}: {error}") from error
    try:
        check_it_is_ours(connection, path, new_is_fine=True)
        connection.execute("PRAGMA locking_mode = EXCLUSIVE")  # keep the file to ourselves until we close it
        connection.executescript(f"BEGIN EXCLUSIVE; PRAGMA application_id = {OUR_DATABASE}; {TABLE} COMMIT;")
        _ensure_details_column(connection)
    except sqlite3.Error as error:
        connection.close()
        raise StorageError(explain(error, path)) from error
    except StorageError:
        connection.close()
        raise
    return connection


def _ensure_details_column(connection):
    columns = {row[1] for row in connection.execute("PRAGMA table_info(logins)")}
    if "details" not in columns:
        with connection:
            connection.execute("ALTER TABLE logins ADD COLUMN details TEXT")


def check_it_is_ours(connection, path, new_is_fine):
    (number,) = connection.execute("PRAGMA application_id").fetchone()
    (tables,) = connection.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
    if number == OUR_DATABASE or (new_is_fine and number == 0 and tables == 0):
        return
    raise StorageError(f"{path} is not a database of this service. It was not changed.")


def explain(error, path):
    if "locked" in str(error):
        return f"{path} is in use. Is the service already running? Stop it first."
    if "not a database" in str(error):
        return f"{path} is not a database of this service. It was not changed."
    return f"Can't use {path}: {error}"


def remove_database(path):
    """Delete our own database file. Return False if there is none.

    Any other file, or a database that is in use, gives an error and is not deleted.
    """
    path = Path(path)
    if not path.exists():
        return False
    if not path.is_file():
        raise StorageError(f"{path} is not a file. Nothing was deleted.")
    connection = sqlite3.connect(path, timeout=1)
    try:
        check_it_is_ours(connection, path, new_is_fine=False)
        connection.execute("BEGIN EXCLUSIVE")  # fails if a running service uses the file
        connection.rollback()
    except sqlite3.Error as error:
        raise StorageError(explain(error, path)) from error
    finally:
        connection.close()  # Windows can't delete an open file
    path.unlink()
    return True
