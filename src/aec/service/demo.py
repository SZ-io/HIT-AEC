"""One-command cross-platform launcher for Account Takeover Shield.

Starts the detection service (and dashboard), waits until it is healthy, opens the browser,
and streams live logins from the generator. Press Ctrl+C to shut everything down cleanly.

From src/aec: python -m service.demo
"""

import argparse
import signal
import subprocess
import sys
import time
import webbrowser

import httpx2

from generator.dataset import accept_any_folder_name, dataset_folder, logins_file
from service.app import HOST, PORT

START_TIMEOUT_SECONDS = 120


def ensure_dataset():
    folder = dataset_folder()
    if not logins_file(folder, "train").exists():
        print("Dataset not found — generating default dataset (seed 42, 24 weeks)...", flush=True)
        subprocess.run([sys.executable, "-m", "generator.dataset"], check=True)


def wait_for_service(url, process, timeout=START_TIMEOUT_SECONDS):
    deadline = time.monotonic() + timeout
    with httpx2.Client(base_url=url, trust_env=False, timeout=5) as client:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("The detection service exited before becoming ready.")
            try:
                if client.get("/health").status_code == 200:
                    return
            except httpx2.HTTPError:
                pass
            time.sleep(0.5)
    raise RuntimeError(f"The detection service did not start within {timeout} seconds.")


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_demo(port=PORT, seconds=1.0, fresh=True, include_attacks=True, open_browser=True):
    ensure_dataset()
    url = f"http://{HOST}:{port}"
    service_cmd = [sys.executable, "-m", "service.app", "--port", str(port)]
    if fresh:
        service_cmd.append("--fresh")
    sender_cmd = [sys.executable, "-m", "service.send_logins", "--seconds", str(seconds), "--url", url]
    if include_attacks:
        sender_cmd.append("--attacks")

    service_proc = None
    sender_proc = None

    def handle_signal(signum, frame):
        raise KeyboardInterrupt

    previous_sigterm = signal.signal(signal.SIGTERM, handle_signal)
    try:
        print(f"Starting detection service on {url} ...", flush=True)
        service_proc = subprocess.Popen(service_cmd)
        wait_for_service(url, service_proc)
        print(f"Dashboard ready: {url}  (Press Ctrl+C to stop everything)", flush=True)
        if open_browser:
            webbrowser.open(url)
        sender_proc = subprocess.Popen(sender_cmd)
        while service_proc.poll() is None:
            if sender_proc.poll() is not None:
                # Keep the dashboard running even after the finite stream finishes.
                time.sleep(0.5)
            else:
                time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nStopping Account Takeover Shield...", flush=True)
    finally:
        stop_process(sender_proc)
        stop_process(service_proc)
        signal.signal(signal.SIGTERM, previous_sigterm)
        print("Stopped cleanly.", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Start the service, dashboard, and live login generator together.")
    parser.add_argument("--port", type=int, default=PORT, help="port for the service and dashboard")
    parser.add_argument("--seconds", type=float, default=1.0, help="seconds between generated live logins")
    parser.add_argument("--keep-db", action="store_true", help="continue from the existing service database")
    parser.add_argument("--no-attacks", action="store_true", help="stream only normal logins")
    parser.add_argument("--no-browser", action="store_true", help="do not automatically open the browser")
    options = parser.parse_args()
    if options.seconds < 0:
        parser.error("--seconds can't be negative")
    accept_any_folder_name()
    try:
        run_demo(
            port=options.port,
            seconds=options.seconds,
            fresh=not options.keep_db,
            include_attacks=not options.no_attacks,
            open_browser=not options.no_browser,
        )
    except RuntimeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
