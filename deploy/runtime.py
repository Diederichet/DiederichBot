import asyncio
import ctypes
import logging
import os
import signal
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO


class AlreadyRunning(RuntimeError):
    pass


@contextmanager
def instance_lock(path: Path):
    # Keep the file in place so all processes always lock the same file.
    with path.open("a+b") as handle:
        try:
            _lock(handle)
        except (BlockingIOError, PermissionError) as error:
            raise AlreadyRunning from error
        yield


def _lock(handle: BinaryIO) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno == 13:
                raise AlreadyRunning from error
            raise
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def keep_windows_awake():
    if os.name != "nt":
        yield
        return

    continuous = 0x80000000
    system_required = 0x00000001
    set_state = ctypes.windll.kernel32.SetThreadExecutionState
    set_state.argtypes = (ctypes.c_uint,)
    set_state.restype = ctypes.c_uint
    previous = set_state(continuous | system_required)
    if not previous:
        logging.getLogger(__name__).warning(
            "Could not request Windows sleep inhibition."
        )
    try:
        yield
    finally:
        if previous:
            set_state(continuous)


@contextmanager
def shutdown_signals(stop: asyncio.Event, *, supervisor_pipe=None):
    loop = asyncio.get_running_loop()
    previous = {}

    def request_stop(*_):
        loop.call_soon_threadsafe(stop.set)

    def watch_pipe():
        try:
            os.read(supervisor_pipe.fileno(), 1)
        except OSError:
            pass
        try:
            request_stop()
        except RuntimeError:
            pass  # The event loop has already closed.

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, request_stop)
        if supervisor_pipe is not None:
            threading.Thread(target=watch_pipe, daemon=True).start()
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
