"""Is a line complete and stored before the program goes on?"""

from __future__ import annotations

import errno
import fcntl
import os
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from signal_engine import _durable


@pytest.fixture
def descriptor(tmp_path: Path) -> Iterator[int]:
    descriptor = os.open(tmp_path / "file", os.O_CREAT | os.O_RDWR)
    yield descriptor
    os.close(descriptor)


def test_a_drive_that_takes_little_at_a_time_gets_the_whole_text(
    tmp_path: Path, descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_write = os.write
    monkeypatch.setattr(os, "write", lambda to, data: real_write(to, data[:3]))
    _durable.write_all(descriptor, "one whole line, with an ü\n")
    assert (tmp_path / "file").read_text(encoding="utf-8") == "one whole line, with an ü\n"


def test_the_strong_flush_is_used_where_it_exists(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[object] = []
    monkeypatch.setattr(fcntl, "F_FULLFSYNC", 51, raising=False)
    monkeypatch.setattr(fcntl, "fcntl", lambda _, command: asked.append(command))
    monkeypatch.setattr(os, "fsync", lambda _: asked.append("the usual flush"))
    _durable.flush(descriptor)
    assert asked == [51]


def test_the_usual_flush_is_used_where_the_strong_one_is_not_known(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unknown_command(*_: object) -> None:
        raise OSError(errno.ENOTSUP, "Operation not supported")

    asked: list[int] = []
    monkeypatch.setattr(fcntl, "F_FULLFSYNC", 51, raising=False)
    monkeypatch.setattr(fcntl, "fcntl", unknown_command)
    monkeypatch.setattr(os, "fsync", asked.append)
    _durable.flush(descriptor)
    assert asked == [descriptor]


def test_an_error_of_the_drive_is_not_a_missing_command(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_drive(*_: object) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(fcntl, "F_FULLFSYNC", 51, raising=False)
    monkeypatch.setattr(fcntl, "fcntl", broken_drive)
    with pytest.raises(OSError, match="Input/output error"):
        _durable.flush(descriptor)


def test_the_usual_flush_is_used_where_there_is_no_other(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[int] = []
    monkeypatch.delattr(fcntl, "F_FULLFSYNC", raising=False)
    monkeypatch.setattr(os, "fsync", asked.append)
    _durable.flush(descriptor)
    assert asked == [descriptor]


def test_a_directory_is_stored_as_well(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stored: list[int] = []
    monkeypatch.setattr(_durable, "flush", lambda opened: stored.append(os.fstat(opened).st_ino))
    _durable.flush_directory(tmp_path)
    assert stored == [tmp_path.stat().st_ino]


def test_a_lock_is_free_again_when_its_file_is_closed(tmp_path: Path, descriptor: int) -> None:
    with (tmp_path / "file").open("rb") as other:
        _durable.lock(other.fileno(), wait_seconds=0)
        with pytest.raises(_durable.StillLockedError, match=r"after 0\.02 seconds"):
            _durable.lock(descriptor, wait_seconds=0.02)
    _durable.lock(descriptor, wait_seconds=0)


def test_only_the_process_that_took_a_lock_gives_it_back(tmp_path: Path, descriptor: int) -> None:
    """A child process made by fork has the same lock, and its parent may still be at work."""
    with (tmp_path / "file").open("rb") as other:
        _durable.lock(other.fileno(), wait_seconds=0)
        _durable.unlock(other.fileno(), taken_by=os.getpid() + 1)
        with pytest.raises(_durable.StillLockedError):
            _durable.lock(descriptor, wait_seconds=0)
        _durable.unlock(other.fileno(), taken_by=os.getpid())
        _durable.lock(descriptor, wait_seconds=0)


def test_a_lock_that_is_given_back_in_time_is_taken(tmp_path: Path, descriptor: int) -> None:
    with (tmp_path / "file").open("rb") as other:
        _durable.lock(other.fileno(), wait_seconds=0)
        give_back = threading.Timer(0.05, fcntl.flock, (other, fcntl.LOCK_UN))
        give_back.start()
        _durable.lock(descriptor, wait_seconds=30)
        give_back.join()
