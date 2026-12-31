"""The web service. It receives logins, returns their risk score and decision, and shows the dashboard.

From src/aec: python -m service.app
"""

import argparse
import mimetypes
import socket
import sqlite3
import sys
from pathlib import Path
from typing import Annotated
from uuid import UUID

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from generator.dataset import DATA_FOLDER, accept_any_folder_name
from login_event import LoginEvent
from service.detector import Detector, LoginConflict, LoginNotScorable, dataset_logins, load_models
from service.simulate import ATTACK_TYPES, UnknownAttackError, simulate_attack
from service.storage import ScoredLogin, Storage, StorageError, remove_database
from service.stream_runner import LiveStreamController

DATABASE = DATA_FOLDER / "service.db"  # not committed to GitHub
HOST = "127.0.0.1"  # only programs on this computer can reach the service
PORT = 8000
DASHBOARD = Path(__file__).parent.parent / "dashboard" / "page"

# Python takes the types of files from the Windows settings, and some programs change them there.
# With a wrong type, the browser ignores the style of the page.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")

# FastAPI doesn't see the login format by itself, because read_login reads the text. This shows it in /docs.
LOGIN_BODY = {
    "requestBody": {"required": True, "content": {"application/json": {"schema": LoginEvent.model_json_schema()}}}
}


class Feed(BaseModel):
    """What the dashboard shows."""

    counts: dict[str, int]  # {decision: all the logins that got it}
    logins: list[ScoredLogin]  # only the latest, newest first
    thresholds: dict[str, float]  # {monitor, extra_verification, block}
    streaming: bool = False  # whether the live simulated login stream is running


class DashboardFiles(StaticFiles):
    """Sends the files of the dashboard. The browser must check for changes, so it never shows an old version."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


async def read_login(request: Request):
    """Read the login from the JSON text, with the same strict check as everywhere in the project."""
    try:
        return LoginEvent.model_validate_json(await request.body())
    except ValidationError as error:
        raise HTTPException(422, f"Invalid login. {describe(error)}") from error


def describe(error):
    """One short line with every problem, such as "country: Field required"."""
    problems = [f"{p['loc'][0]}: {p['msg']}" if p["loc"] else p["msg"] for p in error.errors()]
    return "; ".join(dict.fromkeys(problems))  # without repeating a problem


def create_app(detector, stream_controller=None):
    app = FastAPI(title="Account Takeover Shield")
    stream = stream_controller or LiveStreamController(detector)
    app.state.stream = stream

    @app.post("/logins", status_code=201, openapi_extra=LOGIN_BODY)
    def score_login(login: Annotated[LoginEvent, Depends(read_login)], response: Response) -> ScoredLogin:
        """Score one login. 201 is a new login, and 200 is one that was already saved."""
        try:
            scored, is_new = detector.process(login)
        except LoginConflict as error:
            raise HTTPException(409, str(error)) from error
        except LoginNotScorable as error:
            raise HTTPException(422, f"Invalid login. {error}") from error
        if not is_new:
            response.status_code = 200
        return scored

    @app.get("/logins")
    def latest_logins(limit: Annotated[int, Query(ge=1, le=1000)] = 50) -> list[ScoredLogin]:
        """The latest scored logins, newest first."""
        return detector.latest(limit)

    @app.get("/logins/{login_id}")
    def one_login(login_id: UUID) -> ScoredLogin:
        scored = detector.find(login_id)
        if scored is None:
            raise HTTPException(404, f"There is no scored login with the ID {login_id}")
        return scored

    @app.get("/feed")
    def feed(limit: Annotated[int, Query(ge=1, le=1000)] = 100) -> Feed:
        """What the dashboard shows: a count for each decision, thresholds, and the latest scored logins."""
        counts, logins = detector.feed(limit)
        return Feed(counts=counts, logins=logins, thresholds=detector.decision_thresholds, streaming=stream.is_running)

    @app.post("/stream/start")
    def start_stream(
        seconds: Annotated[float | None, Query(ge=0)] = None,
        attacks: bool | None = None,
    ):
        """Start or resume the simulated live login stream."""
        running = stream.start(seconds=seconds, include_attacks=attacks)
        return {"streaming": running}

    @app.post("/stream/stop")
    def stop_stream():
        """Pause the simulated live login stream."""
        running = stream.stop()
        return {"streaming": running}

    @app.post("/simulate/{attack_type}", status_code=201)
    def simulate(attack_type: str) -> ScoredLogin:
        """Run a real simulated attack through the live detection pipeline and return its decision."""
        try:
            return simulate_attack(detector, attack_type)
        except UnknownAttackError as error:
            raise HTTPException(404, str(error)) from error
        except LoginConflict as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/health")
    def health():
        logins, scored = detector.count()
        return {
            "status": "ok",
            "models": list(detector.thresholds),
            "logins_in_history": logins,
            "scored_logins": scored,
            "attack_types": list(ATTACK_TYPES),
            "streaming": stream.is_running,
        }

    app.mount("/", DashboardFiles(directory=DASHBOARD, html=True))  # last, so the addresses above come first
    return app


def start_detector(database, fresh=False):
    """Load everything the service needs. With fresh, the old database is removed first."""
    models = load_models()
    if fresh:
        dataset_logins()  # if the dataset is missing, stop before anything is deleted
        if remove_database(database):
            print(f"--fresh: deleted the old service database {database}")
        else:
            print(f"--fresh: there was no old service database in {database}, so nothing was deleted")
    detector = Detector(Storage(database), models)
    logins, scored = detector.count()
    print(f"Database: {database}")
    print(f"History: {logins} logins, {scored} of them scored by the service")
    return detector


def check_port(port):
    """Stop before anything is loaded or deleted, if another program already uses the port."""
    try:
        socket.create_server((HOST, port)).close()
    except (OSError, OverflowError) as error:
        raise OSError(f"Port {port} can't be used. Choose another one with --port. {error}") from error


def main():
    parser = argparse.ArgumentParser(description="Start the detection service.")
    parser.add_argument("--database", type=Path, default=DATABASE, help="the SQLite file")
    parser.add_argument("--fresh", action="store_true", help="delete the service database and start with a new one")
    parser.add_argument("--port", type=int, default=PORT)
    options = parser.parse_args()
    accept_any_folder_name()
    try:
        check_port(options.port)
        detector = start_detector(options.database, options.fresh)
    except (StorageError, sqlite3.Error, OSError, ValueError) as error:
        sys.exit(f"The service can't start. {error}")
    print(f"Dashboard: http://{HOST}:{options.port}  (Ctrl+C stops the service)", flush=True)
    app = create_app(detector)
    try:
        uvicorn.run(app, host=HOST, port=options.port, log_level="warning")
    except KeyboardInterrupt:
        pass
    finally:
        app.state.stream.stop()
        detector.storage.close()


if __name__ == "__main__":
    main()
