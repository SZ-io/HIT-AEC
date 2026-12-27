"""Sends the live logins of the generator to the service, one at a time and without labels.

From src/aec, while the service is running: python -m service.send_logins --seconds 1.5 --count 100 --attacks
"""

import argparse
import sys

import httpx2

from generator.stream import stream_logins

URL = "http://127.0.0.1:8000"  # the default address of service/app.py


def send(client, logins, show=print):
    """Send the logins and show one line for each answer. Stops with an error if the service refuses one."""
    for login in logins:
        answer = client.post("/logins", content=login.model_dump_json())
        if answer.status_code not in (200, 201):
            raise RuntimeError(refusal(answer))
        show(line(login, answer.json(), already_saved=answer.status_code == 200))


def line(login, scored, already_saved):
    text = (
        f"{login.timestamp:%Y-%m-%d %H:%M}  {login.user_id:<8} {login.city:<14} "
        f"risk {scored['risk_score']:.3f}  {scored['decision']}"
    )
    return text + ("  (already saved)" if already_saved else "")


def refusal(answer):
    text = f"The service refused a login ({answer.status_code}): {answer.text}"
    if answer.status_code == 409:
        text += "\nTo repeat the demo from the beginning, start the service with --fresh."
    return text


def main():
    parser = argparse.ArgumentParser(description="Send new logins to the service, one at a time.")
    parser.add_argument("--seconds", type=float, default=1.5, help="seconds between two logins, 0 for no waiting")
    parser.add_argument("--count", type=int, help="how many logins to send. The default is all of them")
    parser.add_argument("--attacks", action="store_true", help="include attacks. The labels are saved, but never sent")
    parser.add_argument("--url", default=URL, help="the address of the service")
    options = parser.parse_args()
    if options.seconds < 0:
        parser.error("--seconds can't be negative")
    if options.count is not None and options.count < 1:
        parser.error("--count must be at least 1")

    logins = stream_logins(seconds_between=options.seconds, count=options.count, include_attacks=options.attacks)
    try:
        # trust_env=False: a proxy on this computer must not get requests for our local service.
        with httpx2.Client(base_url=options.url, trust_env=False, timeout=30) as client:
            client.get("/health").raise_for_status()  # before the generator starts, which takes a few seconds
            send(client, logins)
    except KeyboardInterrupt:
        pass  # Ctrl+C stops the stream
    except httpx2.HTTPError as error:
        sys.exit(f"Can't reach the service at {options.url}. Start it with: python -m service.app\n{error}")
    except RuntimeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
