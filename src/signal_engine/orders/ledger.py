"""Note every order on disk before it is sent, so that a crash can never send it twice.

Problem: a program that dies between sending an order and noting it down does not know what it
did. It starts again, sends the order once more, and the position is twice as big as planned.
Some brokers refuse a second order with the same id, others do not. So the claim has to be on
this side, stored on disk, before the order leaves. And when it is unknown whether an order left,
the ledger has to ask and not to guess.

Lesson: a program that is still sending looks like one that died, and a caller that caught the
error of a send looks like one that had no error. With earlier versions of this ledger "not sent"
could be noted for an order that was on its way. Now a second lock is held from the claim to its
answer, and without an answer a child process that is still sending keeps it.

Limits: one ledger for one account, on one machine. A second machine has its own ledger and
knows nothing about this one. The ledger says which orders left, not which were filled. While
the answer to one order is open no other order can be claimed, so it is made for a handful of
orders a day and not for thousands. When whole lines at the end get lost, a program that has seen
them notices it, but none that starts later: never clean the file up, and never put back an old
copy as it is. The locks keep out only programs that use this module.

A symbolic link to the ledger is followed. Stop every program before you make it lead somewhere
else, and move the ledger there with its second file. A program that still runs stops when it sees
the change, but in the middle of an order only after the order has left. And a program that starts
in between finds no claim. Under any other second name, as a hard link or as a single file that is
mounted into a container, the ledger would have a second lock of its own.

When a program dies or gives up during a send its lock is free, unless a child process made by
``fork`` during that send lives on: then all have to wait for that child, its own program as well.
Nothing else that goes on sending can be seen from here: no thread, no worker process that was
there before the claim, and no process that was started in another way. ``multiprocessing`` uses
another way on a Mac, and from Python 3.14 on also on Linux, unless you ask it for ``fork``.

The file is a small write-ahead log, and it reads like a diary, one JSON object in each line::

    {"line": 1, "kind": "ledger", "version": 1}
    {"line": 2, "kind": "claim", "key": "...", "at": "...", "process": 4711, "host": "...",
     "order": {"symbol": "ABC", "side": "buy", "quantity": "10"}}
    {"line": 3, "kind": "answer", "key": "...", "at": "...", "outcome": "sent", "evidence": "..."}

A claim is followed by its answer and by nothing else, so only the last claim can be open. An
order leaves after the whole line of its claim is stored. So half a line at the end, left by a
crash or a full disk, is removed. With any other damage the whole file is refused.

There are two locks. The one on the file is held while a line is read or written. The other one,
on the empty file ``<name>.sending`` next to it, is held from a claim to its answer. That file is
no leftover of a crash. When it is deleted, the ledger stops until you have looked.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Iterator, Mapping
from contextlib import (
    AbstractContextManager,
    ExitStack,
    contextmanager,
    nullcontext,
    suppress,
)
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from signal_engine import _durable
from signal_engine.orders.order import Receipt

_log = logging.getLogger(__name__)
_VERSION = 1

# Where each path led when this program found a ledger there for the first time. A program that
# makes a new ClaimLedger for each order keeps to that file as well: its claims are in no other.
_FOUND_FIRST: dict[Path, Path] = {}

# The claims that this program has seen in each ledger. They only ever get more.
_SEEN: dict[Path, dict[str, Claim]] = {}

_AN_OLD_COPY = (
    "An old copy of the ledger lacks the newest orders, and they would be sent again: note each of "
    "them in it with claim() and answer(), under the same key, before any program starts"
)
_BEFORE_A_REPAIR = (
    "Keep a copy of the file before you repair it or make a new one. Each order that is missing "
    "after that would be sent again: note it with claim() and answer(), under the same key, before "
    "any program starts"
)
_START_NONE_YET = (
    "Stop every program and start none yet: an order that is noted only in the old file would be "
    "sent again"
)


class Outcome(StrEnum):
    """What became of an order that was claimed."""

    SENT = "sent"
    NOT_SENT = "not sent"


@dataclass(frozen=True)
class Claim:
    """The right to send one order once. Without an ``outcome`` it is unknown whether it left."""

    key: str
    order: Mapping[str, str]
    at: str
    process: int
    host: str
    outcome: Outcome | None = None
    evidence: str = ""

    def __str__(self) -> str:
        """Name the order and who claimed it."""
        return f"{self.key!r} (claimed at {self.at} by process {self.process} on {self.host})"


class LedgerError(Exception):
    """The ledger is missing, damaged or in use. Nothing may be sent."""


class StillSendingError(LedgerError):
    """Another process or thread is between a claim and its answer at this moment. Wait for it.

    It can also be a child process that a failed send has left behind. ``claim`` is None when the
    claim is not noted yet, or the answer already.
    """

    def __init__(self, claim: Claim | None) -> None:
        super().__init__(
            "another process or thread is at work with this ledger, try again"
            if claim is None
            else f"another process or thread is still sending the order {claim}. Wait for its end. "
            "If the process named here has ended, or is this one, a child process of it is still "
            "at work, and lsof names it for the file that ends in .sending"
        )
        self.claim = claim


class AlreadyClaimedError(Exception):
    """The order was claimed before, and its answer is known. It must not be sent again."""

    def __init__(self, claim: Claim) -> None:
        super().__init__(
            f"the order {claim.key!r} was claimed before: {claim.outcome} ({claim.evidence})"
        )
        self.claim = claim


class AskTheBrokerError(Exception):
    """An order was claimed, and it may have left. Only the broker can tell.

    ``receipt`` is what the broker answered, when it did answer.
    """

    def __init__(self, claim: Claim, reason: str, receipt: Receipt | None = None) -> None:
        super().__init__(
            f"{reason}. Ask the broker whether it has the order {claim}. If it says no, ask again "
            "a little later, because the order can still be on its way. Then note the answer in "
            "the ledger. Do not send it again."
        )
        self.claim = claim
        self.receipt = receipt


class ClaimLedger:
    """A file in which each order can be claimed once, ever."""

    def __init__(self, path: Path | str, *, wait_seconds: float = 10.0) -> None:
        """Use the ledger at this path, and wait up to this long for other programs.

        A symbolic link is followed here, so that both names lead to the same second lock. When it
        leads to another file later, every step ends with a LedgerError, also with a new object.
        """
        self._given = Path(path).absolute()
        self._path = _FOUND_FIRST.get(self._given, _where_it_leads(self._given))
        self._wait_seconds = wait_seconds
        self._sending: tuple[int, int] | None = None  # the process and the thread that send
        self._unanswered = False  # an order of this block may be on its way

    @classmethod
    def create(cls, path: Path | str) -> ClaimLedger:
        """Start a new ledger. This is a step of its own, done once by a person.

        A ledger that is missing on an ordinary day is not a fresh start. If it were created
        without a word, every order of the past could be sent again.

        The file is written under another name, and gets its own by a hard link when it is whole. So
        an error or Ctrl+C leaves no ledger or a whole one, and no file is ever replaced. The file
        with the other name can stay behind, and nobody needs it. On a drive without hard links,
        exFAT for example, this ends with an error.
        """
        given, path = path, _where_it_leads(Path(path))
        if path.exists():  # an old ledger that has lost its second lock must not get a new one
            raise FileExistsError(
                f"{path} is there already. A ledger is created once, and after that every program "
                "opens it with ClaimLedger(path). Do not delete it, because its orders could be "
                "sent again"
            )
        with NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.") as draft:
            _store(draft.fileno(), json.dumps({"line": 1, "kind": "ledger", "version": _VERSION}))
            _second_lock(path).touch(mode=0o600)
            path.hardlink_to(draft.name)
        _durable.flush_directory(path.parent)
        _SEEN.pop(path, None)
        return cls(given)

    @contextmanager
    def sending(self) -> Iterator[None]:
        """Keep the other programs out from the claim to its answer, as ``send_once`` does.

        A claim without an answer means that a program is still at work, or that it died. While
        this block runs, ``claim``, ``answer`` and ``open_claim`` wait in every other program,
        and then raise StillSendingError. When the program dies or the block ends, the lock is
        free. But as long as the claim of this block has no answer, a child process that was made
        by ``fork`` in it keeps the lock: it may still be sending.

        So note in this block only what the broker itself has answered. After any other error
        leave the block first, and note the answer after that. Then ``answer`` waits for such a
        child. Inside of the block it does not.

        A block inside of a block is refused with a RuntimeError. So ``send_once``, which makes a
        block of its own, is refused as well. Threads are kept apart like programs, but two
        coroutines of one thread are not.
        """
        if self._sending == _this_thread():
            raise RuntimeError(
                "each order needs a block of its own: leave this one of sending() first, and call "
                "send_once without a block, because it makes one"
            )
        with ExitStack() as stack:
            try:
                self._path.stat()  # no lock without a ledger
                stack.enter_context(
                    self._locked(_second_lock(self._path), os.O_RDWR, until_answered=True)
                )
            except _durable.StillLockedError:
                with self._open() as ledger:
                    raise StillSendingError(ledger.open_claim) from None
            except OSError as error:
                raise self._unusable(error) from error
            try:
                self._sending, self._unanswered = _this_thread(), False
                yield
            finally:
                self._sending = None

    def claim(self, key: str, order: Mapping[str, str]) -> Claim:
        """Take the right to send this order. When this returns, the claim is stored on disk.

        Do it inside of ``sending``, and send the order in the same block. ``sending`` says when
        to note the answer.

        Raises AskTheBrokerError while any claim is open, and AlreadyClaimedError when this key
        was used before, whatever the answer was.
        """
        if not key.strip():
            raise ValueError("an order needs a key")
        with self._alone(), self._open() as ledger:
            if ledger.open_claim is not None:
                raise AskTheBrokerError(ledger.open_claim, "An earlier order has no answer yet")
            if key in ledger.claims:
                raise AlreadyClaimedError(ledger.claims[key])
            self._unanswered = True
            return ledger.add(
                kind="claim",
                key=key,
                at=_now(),
                process=os.getpid(),
                host=os.uname().nodename,
                order=dict(order),
            )

    def answer(self, key: str, outcome: Outcome, evidence: str) -> Claim:
        """Note what became of the open claim, and how that is known.

        ``Outcome.NOT_SENT`` needs care after a crash or a timeout. The broker may not know the
        order *yet*, because the last words of a program can still be on their way. Wait a little,
        and ask again, before you note it.
        """
        if not evidence.strip():
            raise ValueError("an answer needs evidence: the id at the broker, or who looked where")
        with self._alone(), self._open() as ledger:
            if ledger.open_claim is None or ledger.open_claim.key != key:
                raise LedgerError(f"there is no open claim for the order {key!r}")
            claim = ledger.add(
                kind="answer", key=key, at=_now(), outcome=outcome, evidence=evidence
            )
            self._unanswered = False
            return claim

    def claims(self) -> dict[str, Claim]:
        """Return every claim by its key, oldest first, also one that is being sent just now."""
        with self._open() as ledger:
            return dict(ledger.claims)

    def open_claim(self) -> Claim | None:
        """Return the claim without an answer, if there is one. Ask this when the program starts."""
        with self._alone(), self._open() as ledger:
            return ledger.open_claim

    def _alone(self) -> AbstractContextManager[None]:
        """Go on in the block that this thread is in, or make one for a single step."""
        return nullcontext() if self._sending == _this_thread() else self.sending()

    @contextmanager
    def _open(self) -> Iterator[_OpenLedger]:
        """Open, lock and read the file, and make sure at the end that it is still the same one."""
        try:
            with self._locked(self._path, os.O_RDWR | os.O_APPEND) as descriptor:
                ledger = _read(descriptor, self._path)
                _FOUND_FIRST.setdefault(self._given, self._path)
                _require_every_order(ledger.claims, self._path)
                yield ledger
                self._require_same_place()
                _require_same_file(descriptor, self._path)
        except _durable.StillLockedError as error:
            raise LedgerError(f"{self._path} is in use: {error}") from None
        except OSError as error:
            raise self._unusable(error) from error

    @contextmanager
    def _locked(self, path: Path, flags: int, *, until_answered: bool = False) -> Iterator[int]:
        """Open a file and hold its only lock until the block ends.

        A child process made by ``fork`` has the same lock, and when it is given back the child
        loses it, too. A child that a failed ``send`` left behind may still be sending. So with
        ``until_answered`` the lock is not given back while a claim has no answer, whether the
        block ended with an error or not. It is free when nobody has the file open any more.
        """
        self._require_same_place()
        process, descriptor = os.getpid(), os.open(path, flags)
        try:
            _durable.lock(descriptor, wait_seconds=self._wait_seconds)
            try:
                _require_same_file(descriptor, path)
                yield descriptor
            finally:
                if not (until_answered and self._unanswered):
                    _durable.unlock(descriptor, taken_by=process)
        finally:
            os.close(descriptor)

    def _require_same_place(self) -> None:
        """Stop when the path leads to another file than at the start, and say how to go on.

        Each place has its full name in the advice. "Move it to where the link leads now" was read
        as "into that directory", and there the old file lay next to the new one.
        """
        now = _where_it_leads(self._given)
        if now == self._path:
            return
        change = (
            f"{self._given} leads to {now}, but when this program started it led to {self._path}"
        )
        # Whoever moves a file can leave a link in its place. To move that would destroy the ledger.
        if _where_it_leads(self._path) != self._path or not self._path.exists():
            raise LedgerError(
                f"{change}, and that file is not there any more. {_START_NONE_YET}. Look whether "
                "the new file has every order of the old one, also the newest. If not, find the "
                "old file, note in it with claim() and answer() what only the new one has, under "
                f"the same keys, and move it to {now}. Then start every program again"
            )
        raise LedgerError(
            f"{change}. {_START_NONE_YET}. If the new file has orders of its own, note them in the "
            "old one as well with claim() and answer(), under the same keys. Then let the link "
            f"lead back, or move the old file to {now} and its .sending file to "
            f"{_second_lock(now)}, and start every program again"
        )

    def _unusable(self, error: OSError) -> LedgerError:
        self._require_same_place()  # after a move the old file is missing, but it is not lost
        if not isinstance(error, FileNotFoundError):
            return LedgerError(f"{self._path} cannot be used: {error}")
        if self._path.exists():
            return LedgerError(
                f"{_second_lock(self._path)} is missing, so it is unknown whether a program is "
                "sending just now. Make sure that none is, and put an empty file there. "
                f"{_AN_OLD_COPY}"
            )
        return LedgerError(
            f"{self._path} is missing. Look for the lost file first. {_AN_OLD_COPY}. Only a new "
            "account starts with ClaimLedger.create()"
        )


@dataclass(frozen=True)
class _OpenLedger:
    """The file while it is open and locked."""

    descriptor: int
    size: int
    lines: int
    claims: dict[str, Claim]

    @property
    def open_claim(self) -> Claim | None:
        return _open_claim(self.claims)

    def add(self, **record: object) -> Claim:
        """Store one more line, and return its claim as every later reader will see it.

        The line is read back before it is written, so the file never gets one that it would
        refuse tomorrow. When the line cannot be stored, the file gets its old length back.
        """
        line = json.dumps({"line": self.lines + 1, **record})
        claim = _read_line(json.loads(line), self.lines + 1, self.claims)
        try:
            _store(self.descriptor, line)
        except OSError:
            # If this fails as well, what stays does no harm: half a line, which the next reader
            # removes, or a whole claim, which makes the next program ask the broker.
            with suppress(OSError):
                os.ftruncate(self.descriptor, self.size)
                _durable.flush(self.descriptor)
            raise
        self.claims[claim.key] = claim
        return claim


def _this_thread() -> tuple[int, int]:
    return os.getpid(), threading.get_ident()


def _where_it_leads(given: Path) -> Path:
    """Follow every symbolic link in a path, also when there is no file at its end.

    ``Path.resolve`` is no help here. A link that leads to itself is a RuntimeError for it up to
    Python 3.12 and nothing special later, and it hides that a directory cannot be read.
    """
    try:
        return Path(os.path.realpath(given, strict=True))
    except FileNotFoundError:
        return Path(os.path.realpath(given))
    except OSError as error:
        raise LedgerError(
            f"{given} cannot be looked at, so it is unknown which file is the ledger: {error}"
        ) from error


def _second_lock(path: Path) -> Path:
    return path.with_name(f"{path.name}.sending")


def _require_same_file(descriptor: int, path: Path) -> None:
    """Stop when the path leads to another file by now, for example to a restored copy."""
    if not os.path.samestat(os.fstat(descriptor), path.stat()):
        raise LedgerError(f"{path} was replaced while it was in use. {_AN_OLD_COPY}")


def _require_every_order(claims: dict[str, Claim], path: Path) -> None:
    """Stop when an order is missing that this program has seen here, for example in an old copy."""
    missing = [key for key in _SEEN.get(path, ()) if key not in claims]
    if missing:
        raise LedgerError(
            f"{path} lacks the order {missing[-1]!r}, and this program has seen it there. "
            f"{_AN_OLD_COPY}"
        )
    _SEEN[path] = claims


def _store(descriptor: int, line: str) -> None:
    _durable.write_all(descriptor, line + "\n")
    _durable.flush(descriptor)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _read(descriptor: int, path: Path) -> _OpenLedger:
    """Read the whole file or refuse it, and repair only an end that was broken off."""
    with os.fdopen(descriptor, "rb", closefd=False) as file:
        content = file.read()
    whole = _without_half_a_line(content)
    claims = _parse(whole, path)
    if len(whole) < len(content):
        os.ftruncate(descriptor, len(whole))
        _durable.flush(descriptor)
        _log.warning("removed half a line from the end of %s: %r", path, content[len(whole) :])
    elif len(whole) > len(content):
        _durable.write_all(descriptor, "\n")
        _durable.flush(descriptor)
        _log.warning("added the line break that was missing at the end of %s", path)
    return _OpenLedger(descriptor, len(whole), whole.count(b"\n"), claims)


def _without_half_a_line(content: bytes) -> bytes:
    """Return the content without a line that a crash or a full disk broke off.

    Only the beginning of the next line counts as such. A line that lacks nothing but its line
    break is whole, and it gets one. Everything else at the end stays, and the file is refused.
    That includes a whole line with something behind it, because its order may have left.
    """
    number = content.count(b"\n") + 1
    rest = content.rpartition(b"\n")[2]
    beginning = f'{{"line": {number}, '.encode()
    if number == 1 or not rest.startswith(beginning[: len(rest)]):
        return content
    text = rest.decode(errors="replace")
    try:
        _, end = json.JSONDecoder().raw_decode(text)
    except ValueError:
        return content.removesuffix(rest)
    return content + b"\n" if end == len(text) else content


def _parse(content: bytes, path: Path) -> dict[str, Claim]:
    """Return all claims, or refuse the whole file. There is no "mostly readable"."""
    if not content.endswith(b"\n"):
        raise LedgerError(
            f"{path} is empty, or it does not end with a line of a ledger. {_BEFORE_A_REPAIR}"
        )
    claims: dict[str, Claim] = {}
    for number, line in enumerate(content[:-1].split(b"\n"), start=1):
        try:
            record = json.loads(line)
            if number == 1:
                _expect(record, "line", 1)
                _expect(record, "kind", "ledger")
                _expect(record, "version", _VERSION)
            else:
                claim = _read_line(record, number, claims)
                claims[claim.key] = claim
        except (KeyError, TypeError, ValueError) as error:
            raise LedgerError(
                f"line {number} of {path} cannot be trusted: {error}. {_BEFORE_A_REPAIR}"
            ) from error
    return claims


def _open_claim(claims: dict[str, Claim]) -> Claim | None:
    """Return the newest claim when it has no answer. An older one always has one."""
    newest = next(reversed(claims.values()), None)
    return newest if newest is not None and newest.outcome is None else None


def _read_line(record: Mapping[str, Any], number: int, claims: dict[str, Claim]) -> Claim:
    """Read one line as the next one after these claims."""
    _expect(record, "line", number)
    waiting = _open_claim(claims)
    if waiting is not None:
        _expect(record, "kind", "answer")
        _expect(record, "key", waiting.key)
        outcome = Outcome(record["outcome"])
        return replace(waiting, outcome=outcome, evidence=_string(record, "evidence"))
    _expect(record, "kind", "claim")
    if record["key"] in claims:
        raise ValueError("the key was used before")
    return Claim(
        key=_string(record, "key"),
        order={name: _string(record["order"], name) for name in record["order"]},
        at=_string(record, "at"),
        process=int(record["process"]),
        host=_string(record, "host"),
    )


def _expect(record: Mapping[str, Any], name: str, value: object) -> None:
    if record[name] != value:
        raise ValueError(f"{name} is {record[name]!r} and should be {value!r}")


def _string(record: Mapping[str, Any], name: str) -> str:
    value = record[name]
    if not isinstance(value, str):
        raise TypeError(f"{name} is not a string")
    return value
