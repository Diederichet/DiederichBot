"""Restart workers with backoff and request graceful shutdown over a pipe."""

import logging
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path
from time import monotonic

from deploy.runtime import AlreadyRunning, instance_lock
from diederich.config import ROOT, RUNTIME
from diederich.logging_setup import configure_logging

LOG = logging.getLogger(__name__)
PERMANENT_EXITS = {73, 78}


def retry_delay(failures: int) -> int:
    return min(300, 5 * 2 ** min(failures - 1, 6))


def supervise(
    command: list[str],
    stop_file: Path,
    stop: threading.Event,
    *,
    poll_seconds: float = 0.5,
    shutdown_seconds: float = 35,
) -> int:
    def stopping() -> bool:
        return stop.is_set() or stop_file.exists()

    failures = 0
    while not stopping():
        started = monotonic()
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with subprocess.Popen(
            command, cwd=ROOT, stdin=subprocess.PIPE, creationflags=flags
        ) as process:
            LOG.info("Started worker (PID %d)", process.pid)
            try:
                while not stopping() and process.poll() is None:
                    stop.wait(poll_seconds)
            finally:
                process.stdin.close()  # EOF asks the worker to shut down, even if this process dies.
                try:
                    code = process.wait(timeout=shutdown_seconds)
                except subprocess.TimeoutExpired:
                    LOG.warning("Worker exceeded its graceful shutdown deadline")
                    process.kill()
                    code = process.wait()

        if stopping():
            return 0
        if code in PERMANENT_EXITS:
            LOG.error(
                "Worker exited with code %d. Resolve the configuration or instance conflict, then start again.",
                code,
            )
            return 0
        if monotonic() - started >= 300:
            failures = 0
        failures += 1
        delay = retry_delay(failures)
        LOG.warning("Worker exited with code %d. Retrying in %d seconds.", code, delay)
        deadline = monotonic() + delay
        while not stopping() and monotonic() < deadline:
            stop.wait(min(poll_seconds, max(0, deadline - monotonic())))
    return 0


def main() -> int:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    def request_stop(*_):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, request_stop)
    try:
        with instance_lock(RUNTIME / "supervisor.lock"):
            configure_logging(RUNTIME / "logs" / "supervisor.log")
            command = [sys.executable, str(ROOT / "bot.py"), "--supervised"]
            return supervise(command, RUNTIME / "stop.request", stop)
    except AlreadyRunning:
        print("A DiederichBot supervisor is already running.", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
