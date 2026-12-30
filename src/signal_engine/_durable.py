"""Write so that it survives a power cut, and let one process write at a time.

Problem: after "write" and "close" the data may still sit in a buffer. If the machine stops now,
a line that the program has already acted on is gone. On macOS even the usual flush returns when
the drive has the data in its own buffer, and not when it is stored. The system has a stronger
command, so this module asks for that one first, and takes the usual one only where the file
system does not know it.

Limits: for macOS and Linux. The lock works between processes of one machine and may do nothing
on a network drive. A drive that reports data as stored too early cannot be helped from here.
"""

from __future__ import annotations

import errno
import fcntl
import os
import time
from pathlib import Path

_PAUSE_SECONDS = 0.01
_NOT_SUPPORTED = {errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL, errno.ENOTTY}


class StillLockedError(Exception):
    """Another process held the lock for longer than the allowed time."""


def write_all(descriptor: int, text: str) -> None:
    """Write the whole text. One call of ``os.write`` may write only a part of it."""
    data = text.encode()
    while data:
        data = data[os.write(descriptor, data) :]


def flush(descriptor: int) -> None:
    """Return when the drive has stored what was written to the file."""
    strong_flush = getattr(fcntl, "F_FULLFSYNC", None)
    if strong_flush is not None:
        try:
            fcntl.fcntl(descriptor, strong_flush)
        except OSError as error:
            if error.errno not in _NOT_SUPPORTED:
                raise
        else:
            return
    os.fsync(descriptor)


def flush_directory(directory: Path) -> None:
    """Store the list of files in a directory, so that a new file is still found there."""
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        flush(descriptor)
    finally:
        os.close(descriptor)


def lock(descriptor: int, *, wait_seconds: float) -> None:
    """Take the only lock on an open file, and wait up to this long for it."""
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise StillLockedError(
                    f"another process still had the lock after {wait_seconds:g} seconds"
                ) from None
            time.sleep(_PAUSE_SECONDS)
        else:
            return


def unlock(descriptor: int, *, taken_by: int) -> None:
    """Give the lock back, but only in the process that took it.

    A child process made by ``fork`` shares the lock with its parent. So it is not enough that the
    parent closes the file: the child would keep the lock for as long as it lives. And the child
    must never give it back, because the parent may still be at work.
    """
    if os.getpid() == taken_by:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
