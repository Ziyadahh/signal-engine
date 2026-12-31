"""Stop all trading at once, and make sure that the stop holds.

Problem: when something looks wrong, a person or a check has to be able to stop everything, from
any program and any shell. The stop has to survive a restart, and nothing else may lift it by
accident, for example a smaller stop or its release.

Lesson: three mistakes were made before. A file that could not be read was taken for "not
stopped". All strategies shared one stop, so a problem in one would have stopped the others. And
the question "is it stopped?" returned a pair, so that ``if stopped():`` was always true. Here
every doubt means "stopped", a stop has a scope, and the answer is a plain bool or an exception.

Limits: it stops programs that ask, so ask right before every order. It does not cancel an order
that is at the broker already, and it sells nothing. All programs have to see the same directory
and to list the same strategies.

How it works: every stop is a file of its own, and it holds as long as the file is there. The
name begins with ``all`` or with the name of one strategy, followed by a dot. The text in the
file is for people only, so ``touch all.stop`` is enough. Other users of the machine cannot read
what a program wrote into it, but the stop holds for their programs as well. A file with any
other name, perhaps a typing mistake, stops everything. So does a stop that another program wrote
for a strategy which is not listed here, and this program never lifts it. Only hidden files do
not count, those whose name begins with a dot, because the system makes such files on its own.
The directory is made once, by hand: a missing one means "stopped" as well.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from signal_engine import _durable

_log = logging.getLogger(__name__)
_EVERYTHING = "all"
_NOT_LISTED = "a strategy that only another program lists"
_ARCHIVE = "released"
_NAME = re.compile(r"[a-z0-9_-]+")
_WRITTEN_BY_A_PROGRAM = re.compile(r"[a-z0-9_-]+\.\d{8}T\d{12}\.\d+\.stop")


class TradingStoppedError(Exception):
    """Trading is stopped. ``reasons`` says why."""

    def __init__(self, strategy: str, reasons: tuple[str, ...]) -> None:
        super().__init__(f"{strategy} is stopped: {'; '.join(reasons)}")
        self.reasons = reasons


class StopNotWrittenError(Exception):
    """The stop holds in this program only, because its file could not be made."""


@dataclass(frozen=True)
class Release:
    """What a release did, in the words of ``EmergencyStop.reasons``."""

    lifted: tuple[str, ...]
    """The stops that are gone."""

    still_stopped: tuple[str, ...]
    """What still stops the strategies that were to be released."""


class EmergencyStop:
    """The stops of a few strategies, kept as files in one directory."""

    def __init__(
        self,
        directory: Path | str,
        strategies: Collection[str],
        *,
        notify: Callable[[str], None] | None = None,
    ) -> None:
        """Watch a directory. ``notify`` gets a message about each stop and each release.

        The name of a strategy may have only a-z, 0-9, _ and -, because the files of its stops
        are named after it. ``all`` and ``released`` are taken.

        An empty path is refused. It would mean the current directory, where most likely no stop
        lies. ``Path(".")`` is refused as well, because Python cannot tell the two apart.
        """
        if not directory or directory == Path():
            raise ValueError(
                "an emergency stop needs a directory, and an empty path is none. If you mean the "
                "current directory, write Path.cwd()"
            )
        for name in strategies:
            if not _NAME.fullmatch(name) or name in (_EVERYTHING, _ARCHIVE):
                raise ValueError(
                    f"{name!r} cannot be the name of a strategy: use only a-z, 0-9, _ and -, but "
                    f"neither {_EVERYTHING!r} nor {_ARCHIVE!r}, because the files of its stops are "
                    "named after it"
                )
        self._directory = Path(directory)
        self._strategies = frozenset(strategies)
        self._notify = notify
        self._not_written: list[tuple[str, str]] = []

    def is_stopped(self, strategy: str) -> bool:
        """Return True when this strategy may not trade."""
        return bool(self.reasons(strategy))

    def require_running(self, strategy: str) -> None:
        """Raise TradingStoppedError when this strategy may not trade."""
        reasons = self.reasons(strategy)
        if reasons:
            raise TradingStoppedError(strategy, reasons)

    def reasons(self, strategy: str) -> tuple[str, ...]:
        """Return why this strategy may not trade. An empty answer means that it may."""
        if strategy not in self._strategies:
            return (f"{strategy!r} is not one of the known strategies",)
        try:
            files = self._files_for(_EVERYTHING, _NOT_LISTED, strategy)
        except OSError as error:
            return (
                f"the directory of the stops cannot be read ({error}). If it is lost, look for it "
                "first: a new one has none of its stops",
            )
        return (*self._only_here(_EVERYTHING, strategy), *map(self._reason, files))

    def stop(self, reason: str, *, by: str, strategy: str | None = None) -> None:
        """Stop one strategy, or everything when no strategy or an unknown one is named.

        Every call writes a new file. A check that runs every minute should ask ``is_stopped``
        first.

        Raises StopNotWrittenError when no file could be made. This object then stays stopped,
        but the other programs go on trading, and you have to stop them in another way. When only
        the text of the file is missing, the stop holds everywhere, and the message says so.
        """
        scope = strategy or _EVERYTHING
        if scope not in self._strategies and scope != _EVERYTHING:
            scope, reason = _EVERYTHING, f"{reason} (meant for the unknown strategy {strategy!r})"
        text = f"stopped at {_now()} by {by}: {reason}"
        file = self._directory / f"{scope}.{_stamp()}.{os.getpid()}.stop"
        try:
            _write(file, text + "\n")
        except OSError as error:
            if not _is_there(file):
                self._not_written.append((scope, f"{text} (no file could be made: {error})"))
                alarm = f"{scope} is NOT stopped in other programs, no file could be made ({error})"
                self._tell(f"{alarm}. Here it was {text}")
                raise StopNotWrittenError(alarm) from error
            text += f" (the file is there, but it may be incomplete: {error})"
        self._tell(f"{scope} {text}")

    def release(self, reason: str, *, by: str, strategy: str | None = None) -> Release:
        """Lift the stops of one strategy, or those for everything, and say what still stops them.

        Only stops of this scope are lifted, and only those that are there when the call begins.
        A stop for everything therefore goes on when one strategy is released, and the other way
        round. The files are kept in ``released``, with a line about who lifted them and why.

        A stop that another program wrote for a strategy which is not listed here goes on as
        well. An EmergencyStop that lists the strategy can release it.
        """
        if not reason.strip() or not by.strip():
            raise ValueError("a release needs a reason and a name")
        if strategy is not None and strategy not in self._strategies:
            raise ValueError(f"{strategy!r} is not one of the known strategies")
        scope = strategy or _EVERYTHING
        files = self._files_for(scope)
        lifted = (*self._only_here(scope), *map(self._reason, files))
        archive = self._directory / _ARCHIVE
        archive.mkdir(exist_ok=True)
        for name in files:
            with (self._directory / name).open("a", encoding="utf-8") as file:
                file.write(f"released at {_now()} by {by}: {reason}\n")
            (self._directory / name).rename(archive / f"{_stamp()} {name}")
        self._not_written = [entry for entry in self._not_written if entry[0] != scope]
        released = [strategy] if strategy else sorted(self._strategies)
        still = tuple(dict.fromkeys(why for name in released for why in self.reasons(name)))
        if lifted:
            text = f"{scope} released at {_now()} by {by}: {reason}."
            self._tell(" ".join([text, *(f"Still stopped: {why}." for why in still)]))
        return Release(lifted, still)

    def _files_for(self, *scopes: str) -> tuple[str, ...]:
        """Return the files that stop one of these: a strategy, everything, or one not listed."""
        names = sorted(path.name for path in self._directory.iterdir())
        stops = (name for name in names if not name.startswith(".") and name != _ARCHIVE)
        return tuple(name for name in stops if self._scope_of(name) in scopes)

    def _scope_of(self, file: str) -> str:
        first = file.partition(".")[0]
        if first in self._strategies:
            return first
        if first != _EVERYTHING and _WRITTEN_BY_A_PROGRAM.fullmatch(file):
            return _NOT_LISTED
        return _EVERYTHING

    def _only_here(self, *scopes: str) -> tuple[str, ...]:
        """Return the stops of these scopes for which no file could be made."""
        return tuple(text for scope, text in self._not_written if scope in scopes)

    def _reason(self, file: str) -> str:
        try:
            text = (self._directory / file).read_text(encoding="utf-8", errors="replace")
            text = " ".join(text.split()) or "no reason given"
        except OSError as error:
            text = f"its text cannot be read ({error})"
        if self._scope_of(file) == _NOT_LISTED:
            text += f" (another program wrote it, {file.partition('.')[0]!r} is not listed here)"
        return f"{file}: {text}"

    def _tell(self, text: str) -> None:
        _log.warning("%s", text)
        if self._notify is not None:
            try:
                self._notify(text)
            except Exception:  # noqa: BLE001 - a chat that is down must not undo the stop
                _log.exception("the message about the stop could not be sent")


def _write(file: Path, text: str) -> None:
    # A reason may name an account or an amount, so it is not for every user of the machine.
    descriptor = os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        _durable.write_all(descriptor, text)
        _durable.flush(descriptor)
    finally:
        os.close(descriptor)
    _durable.flush_directory(file.parent)


def _is_there(file: Path) -> bool:
    """Say whether other programs see this file. A doubt means that they do not."""
    try:
        return file.exists()
    except OSError:
        return False


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _stamp() -> str:
    return f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}"
