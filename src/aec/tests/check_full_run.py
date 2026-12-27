"""Runs the real commands of the project, as a person does, and checks what they give.

It creates the dataset, starts the service twice, sends live logins, and reads the dashboard.
It uses its own service database, not the one of the demo. GitHub runs it on Windows.

From src/aec: python -m tests.check_full_run
"""

import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx2

from generator.dataset import accept_any_folder_name, dataset_folder
from tests.test_stream import DATASET_HASH, hash_of

LOGINS = 20
START_SECONDS = 120  # the first start loads PyTorch, which can be slow


def check(is_right, text):
    if not is_right:
        sys.exit(f"FAILED: {text}")
    print(f"OK: {text}", flush=True)


def command(module, *options):
    return [sys.executable, "-m", module, *options]


def check_dataset():
    subprocess.run(command("generator.dataset"), check=True)
    found = hash_of(dataset_folder())
    check(found == DATASET_HASH, f"the dataset is identical to the one made on a Mac ({found})")


def check_service(folder, port):
    """Start the service with --fresh, send live logins, and check what the dashboard gets."""
    url = f"http://127.0.0.1:{port}"
    log = folder / "service.log"
    options = ["--fresh", "--database", str(folder / "service.db"), "--port", str(port)]
    with log.open("wb") as output:
        service = subprocess.Popen(command("service.app", *options), stdout=output, stderr=subprocess.STDOUT)
    try:
        with httpx2.Client(base_url=url, trust_env=False, timeout=30) as client:
            wait_until_ready(client, service)
            check(client.get("/feed").json()["logins"] == [], "the service started with a new database")

            live = ["--count", str(LOGINS), "--seconds", "0", "--attacks", "--url", url]
            subprocess.run(command("service.send_logins", *live), check=True)

            page = client.get("/")
            check(page.status_code == 200 and "dashboard.js" in page.text, "the dashboard page answers")
            for file, kind in [("dashboard.css", "text/css"), ("dashboard.js", "text/javascript")]:
                check(kind in client.get(f"/{file}").headers["content-type"], f"{file} is sent as {kind}")
            feed = client.get("/feed").json()
            check(len(feed["logins"]) == sum(feed["counts"].values()) == LOGINS, f"/feed has {feed['counts']}")
    finally:
        service.terminate()
        service.wait(timeout=30)
        print("--- What the service printed:", log.read_text(errors="replace"), "---", sep="\n", flush=True)


def wait_until_ready(client, service):
    end = time.monotonic() + START_SECONDS
    while time.monotonic() < end:
        if service.poll() is not None:
            sys.exit("FAILED: the service stopped while starting")
        try:
            client.get("/health").raise_for_status()
            return
        except httpx2.HTTPError:
            time.sleep(0.5)
    sys.exit(f"FAILED: the service didn't start in {START_SECONDS} seconds")


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return server.getsockname()[1]


def main():
    accept_any_folder_name()
    check_dataset()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary) / "שנה ג׳"  # a Hebrew name with a space, as on a student's computer
        folder.mkdir()
        check_service(folder, free_port())
        check_service(folder, free_port())  # again, so --fresh must delete the database of the first one
    print("Everything works.")


if __name__ == "__main__":
    main()
