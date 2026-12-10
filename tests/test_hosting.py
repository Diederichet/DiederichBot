import os
import signal
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from deploy.runtime import AlreadyRunning, instance_lock
from deploy.supervisor import retry_delay, supervise
from diederich.logging_setup import TokenFormatter


class HostingTests(unittest.TestCase):
    def test_single_instance_lock_is_released(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bot.lock"
            with instance_lock(path), self.assertRaises(AlreadyRunning):
                with instance_lock(path):
                    self.fail("Duplicate instance acquired the lock")
            with instance_lock(path):
                self.assertTrue(path.exists())

    def test_restart_delay_ramps_and_caps(self):
        self.assertEqual(
            [retry_delay(i) for i in range(1, 9)], [5, 10, 20, 40, 80, 160, 300, 300]
        )

    def test_crashed_child_restarts_then_graceful_stop_reaches_new_child(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = root / "events"
            stop_file = root / "stop.request"
            child = root / "worker.py"
            child.write_text(
                "import os, sys\n"
                "from pathlib import Path\n"
                "events = Path(sys.argv[1])\n"
                "with events.open('a') as log:\n"
                "    print(os.getpid(), file=log)\n"
                "os.read(sys.stdin.fileno(), 1)\n"
                "with events.open('a') as log:\n"
                "    print('closed', file=log)\n",
                encoding="utf-8",
            )

            def wait_for_events(count):
                deadline = monotonic() + 10
                while monotonic() < deadline:
                    if events.exists():
                        lines = events.read_text().splitlines()
                        if len(lines) >= count:
                            return lines
                    sleep(0.02)
                self.fail(f"Timed out waiting for {count} worker events")

            with (
                ThreadPoolExecutor(max_workers=1) as executor,
                patch("deploy.supervisor.retry_delay", return_value=1),
            ):
                stop = threading.Event()
                worker = executor.submit(
                    supervise,
                    [sys.executable, str(child), str(events)],
                    stop_file,
                    stop,
                    poll_seconds=0.02,
                    shutdown_seconds=2,
                )
                try:
                    first = wait_for_events(1)[0]
                    os.kill(int(first), signal.SIGTERM)
                    first_event, second_event = wait_for_events(2)
                    self.assertEqual(first, first_event)
                    self.assertNotEqual(first_event, second_event)
                    stop_file.touch()
                    self.assertEqual(worker.result(timeout=5), 0)
                    self.assertEqual(wait_for_events(3)[2], "closed")
                finally:
                    stop.set()

    def test_logger_redacts_token_in_messages(self):
        import logging

        record = logging.LogRecord(
            "bot", logging.INFO, "", 0, "token %s", ("private",), None
        )
        self.assertTrue(
            TokenFormatter("private").format(record).endswith("token [redacted]")
        )
