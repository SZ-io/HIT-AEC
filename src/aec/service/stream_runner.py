"""Background controller that streams simulated live logins into the detector with Start/Stop support."""

import threading

from generator.stream import stream_logins
from service.detector import LoginConflict


class LiveStreamController:
    """Starts and pauses the simulated login stream without losing its place in the timeline."""

    def __init__(self, detector, seconds=1.5, include_attacks=True):
        self.detector = detector
        self.seconds = float(seconds)
        self.include_attacks = bool(include_attacks)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None
        self._iterator = None

    @property
    def is_running(self):
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self, seconds=None, include_attacks=None):
        with self._lock:
            if seconds is not None:
                if seconds < 0:
                    raise ValueError("seconds can't be negative")
                self.seconds = float(seconds)
            if include_attacks is not None:
                if bool(include_attacks) != self.include_attacks:
                    self.include_attacks = bool(include_attacks)
                    self._iterator = None
            if self._thread is not None and self._thread.is_alive():
                return True
            if self._iterator is None:
                self._iterator = stream_logins(seconds_between=0, include_attacks=self.include_attacks)
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, name="aec-live-stream", daemon=True)
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            thread = self._thread
            self._stop_event.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        with self._lock:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None
        return False

    def _run(self):
        while not self._stop_event.is_set():
            with self._lock:
                iterator = self._iterator
                delay = self.seconds
            if iterator is None:
                break
            try:
                login = next(iterator)
            except StopIteration:
                with self._lock:
                    self._iterator = None
                break
            try:
                self.detector.process(login)
            except LoginConflict:
                pass
            except Exception:
                break
            if self._stop_event.wait(delay):
                break
        with self._lock:
            if threading.current_thread() is self._thread:
                self._thread = None
