"""Can an order be claimed twice, and is a damaged ledger ever believed?"""

from __future__ import annotations

import errno
import fcntl
import itertools
import json
import logging
import os
import re
import resource
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from functools import partial
from pathlib import Path
from types import FrameType
from typing import Any, NoReturn

import pytest

from signal_engine import _durable
from signal_engine.orders import (
    AlreadyClaimedError,
    AskTheBrokerError,
    ClaimLedger,
    LedgerError,
    Outcome,
    StillSendingError,
)
from signal_engine.orders import ledger as ledger_module

ORDER = {"symbol": "ABC", "side": "buy", "quantity": "10"}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "orders.jsonl"


@pytest.fixture
def ledger(path: Path) -> ClaimLedger:
    return ClaimLedger.create(path)


@pytest.fixture
def second_lock(path: Path) -> Path:
    return path.with_name(f"{path.name}.sending")


def test_a_new_ledger_has_no_claims_and_is_private(ledger: ClaimLedger, path: Path) -> None:
    assert ledger.claims() == {}
    assert ledger.open_claim() is None
    assert path.stat().st_mode & 0o777 == 0o600


def test_the_path_can_be_given_as_text(path: Path) -> None:
    claim = ClaimLedger.create(str(path)).claim("monday buy ABC", ORDER)
    assert ClaimLedger(str(path)).open_claim() == claim


def test_a_claim_is_on_disk_when_claim_returns(ledger: ClaimLedger, path: Path) -> None:
    claim = ledger.claim("monday buy ABC", ORDER)
    written = json.loads(path.read_text().splitlines()[-1])
    assert (written["key"], written["order"]) == ("monday buy ABC", ORDER)
    assert ClaimLedger(path).open_claim() == claim
    assert (claim.process, claim.host) == (os.getpid(), os.uname().nodename)


@pytest.mark.parametrize("outcome", Outcome)
def test_a_key_can_be_claimed_once_whatever_became_of_it(
    ledger: ClaimLedger, path: Path, outcome: Outcome
) -> None:
    ledger.claim("monday buy ABC", ORDER)
    ledger.answer("monday buy ABC", outcome, "a person looked at the broker's page")
    before = path.read_bytes()
    with pytest.raises(AlreadyClaimedError, match=f"was claimed before: {outcome}") as caught:
        ledger.claim("monday buy ABC", {**ORDER, "quantity": "11"})
    assert caught.value.claim.order == ORDER
    assert path.read_bytes() == before


@pytest.mark.parametrize("key", ["monday buy ABC", "monday buy XYZ"])
def test_while_a_claim_is_open_nothing_else_can_be_claimed(ledger: ClaimLedger, key: str) -> None:
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(AskTheBrokerError, match="Do not send it again") as caught:
        ledger.claim(key, ORDER)
    assert caught.value.claim.key == "monday buy ABC"
    assert f"by process {os.getpid()} on {os.uname().nodename}" in str(caught.value)
    assert caught.value.receipt is None


def test_the_answer_closes_the_claim_and_keeps_the_evidence(
    ledger: ClaimLedger, path: Path
) -> None:
    ledger.claim("monday buy ABC", ORDER)
    ledger.answer("monday buy ABC", Outcome.SENT, "the broker calls it 81")
    ledger.claim("monday buy XYZ", ORDER)
    claims = ClaimLedger(path).claims()
    assert list(claims) == ["monday buy ABC", "monday buy XYZ"]
    assert claims["monday buy ABC"].outcome is Outcome.SENT
    assert claims["monday buy ABC"].evidence == "the broker calls it 81"
    assert claims["monday buy XYZ"].outcome is None


def test_only_the_open_claim_can_be_answered(ledger: ClaimLedger) -> None:
    with pytest.raises(LedgerError, match="no open claim"):
        ledger.answer("monday buy ABC", Outcome.SENT, "81")
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(LedgerError, match="no open claim"):
        ledger.answer("monday buy XYZ", Outcome.SENT, "81")
    ledger.answer("monday buy ABC", Outcome.SENT, "81")
    with pytest.raises(LedgerError, match="no open claim"):
        ledger.answer("monday buy ABC", Outcome.NOT_SENT, "changed my mind")


def test_a_claim_needs_a_key_and_an_answer_needs_evidence(ledger: ClaimLedger) -> None:
    with pytest.raises(ValueError, match="needs a key"):
        ledger.claim(" ", ORDER)
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(ValueError, match="needs evidence"):
        ledger.answer("monday buy ABC", Outcome.SENT, " ")


def test_what_could_not_be_read_again_is_never_written(ledger: ClaimLedger, path: Path) -> None:
    before = path.read_bytes()
    with pytest.raises(TypeError, match="quantity is not a string"):
        ledger.claim("monday buy ABC", {"quantity": 10})  # type: ignore[dict-item]
    assert path.read_bytes() == before
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(ValueError, match="'maybe'"):
        ledger.answer("monday buy ABC", "maybe", "81")  # type: ignore[arg-type]
    assert ledger.open_claim() is not None


def test_a_missing_ledger_is_not_a_fresh_start(path: Path) -> None:
    with pytest.raises(LedgerError, match="missing"):
        ClaimLedger(path).claim("monday buy ABC", ORDER)
    with pytest.raises(LedgerError, match="missing"):
        ClaimLedger(path).claims()
    assert list(path.parent.iterdir()) == []


def test_a_ledger_that_may_not_be_opened_is_a_ledger_error(
    ledger: ClaimLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> NoReturn:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(os, "open", refuse)
    for ask in (ledger.claims, ledger.open_claim, lambda: ledger.claim("monday buy ABC", ORDER)):
        with pytest.raises(LedgerError, match=r"cannot be used: .*Permission denied"):
            ask()


def test_a_new_ledger_is_still_there_after_a_power_cut(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file and its name are stored in two different places on the drive."""
    stored: list[Path] = []
    monkeypatch.setattr(_durable, "flush_directory", stored.append)
    ClaimLedger.create(path)
    assert stored == [path.parent]


def test_a_ledger_that_could_not_be_started_leaves_nothing_behind(path: Path) -> None:
    with room_for(30), pytest.raises(OSError, match="File too large"):
        ClaimLedger.create(path)
    assert list(path.parent.iterdir()) == []
    ClaimLedger.create(path).claim("monday buy ABC", ORDER)


def always_raise(error: type[BaseException]) -> Callable[..., NoReturn]:
    def step(*_: object) -> NoReturn:
        raise error

    return step


@pytest.mark.parametrize("error", [OSError, TypeError, KeyboardInterrupt])
@pytest.mark.parametrize("step", ["write_all", "flush"])
def test_no_kind_of_error_leaves_half_a_ledger_behind(
    path: Path, monkeypatch: pytest.MonkeyPatch, step: str, error: type[BaseException]
) -> None:
    monkeypatch.setattr(_durable, step, always_raise(error))
    with pytest.raises(error):
        ClaimLedger.create(path)
    assert list(path.parent.iterdir()) == []


def stopped_before_line(number: int, program: Callable[[], object]) -> bool:
    """Run a program, and press Ctrl+C before this line of the ledger's own code.

    Return False when the program was done before it came to that line.
    """
    lines = 0

    def trace(frame: FrameType, event: str, _: object) -> Any:
        nonlocal lines
        if event == "line" and frame.f_code.co_filename == ledger_module.__file__:
            lines += 1
            if lines == number:
                raise KeyboardInterrupt
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        program()
    except KeyboardInterrupt:
        return True
    finally:
        sys.settrace(before)
    return False


# Python 3.14 warns when Ctrl+C keeps ``with`` from closing its file. The file is gone all the same.
@pytest.mark.filterwarnings("ignore:Implicitly cleaning up:ResourceWarning")
def test_ctrl_c_at_any_line_leaves_no_ledger_or_a_whole_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_durable, "flush", lambda _: None)  # it is slow, and not the question here
    for line in itertools.count(1):
        path = tmp_path / f"line {line}" / "orders.jsonl"
        path.parent.mkdir()
        stopped = stopped_before_line(line, partial(ClaimLedger.create, path))
        ledger = ClaimLedger(path) if path.exists() else ClaimLedger.create(path)
        ledger.claim("monday buy ABC", ORDER)
        assert sorted(path.parent.iterdir()) == [path, path.with_name(f"{path.name}.sending")]
        if not stopped:
            break
    assert line > 5


def test_a_new_ledger_with_a_name_is_not_taken_away_again(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another program may use it by now."""
    monkeypatch.setattr(_durable, "flush_directory", always_raise(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        ClaimLedger.create(path)
    assert ClaimLedger(path).open_claim() is None


def test_when_another_program_creates_the_ledger_first_its_claims_stay(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def another_program_is_faster(_: int) -> None:
        monkeypatch.undo()
        ClaimLedger.create(path).claim("monday buy ABC", ORDER)

    monkeypatch.setattr(_durable, "flush", another_program_is_faster)
    with pytest.raises(FileExistsError):
        ClaimLedger.create(path)
    claim = ClaimLedger(path).open_claim()
    assert claim is not None
    assert claim.key == "monday buy ABC"


def test_create_does_not_bring_back_a_second_lock_that_was_deleted(
    path: Path, second_lock: Path
) -> None:
    ClaimLedger.create(path)
    second_lock.unlink()
    with pytest.raises(FileExistsError):
        ClaimLedger.create(path)
    assert not second_lock.exists()


def test_no_file_is_left_open(path: Path) -> None:
    def open_files() -> int:
        return len(list(Path("/dev/fd").iterdir()))

    before = open_files()
    ledger = ClaimLedger.create(path)
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(AskTheBrokerError):
        ledger.claim("monday buy XYZ", ORDER)
    ledger.answer("monday buy ABC", Outcome.SENT, "81")
    assert open_files() == before


def test_create_never_replaces_a_ledger(ledger: ClaimLedger, path: Path) -> None:
    """Whoever runs a first try again sees this error, and to delete the file looks like a way out.

    The earlier text said only that a ledger is created once. Who deleted it sent his order twice.
    """
    ledger.claim("monday buy ABC", ORDER)
    with pytest.raises(FileExistsError) as caught:
        ClaimLedger.create(path)
    assert str(caught.value) == (
        f"{path} is there already. A ledger is created once, and after that every program opens it "
        "with ClaimLedger(path). Do not delete it, because its orders could be sent again"
    )
    assert ledger.open_claim() is not None


def lose_everything(_: list[str]) -> str:
    return ""


def keep_half_of_the_first_line(lines: list[str]) -> str:
    return lines[0][:-10]


def end_with_a_stranger(lines: list[str]) -> str:
    return "\n".join([*lines, "{'line'"])


def end_with_half_of_another_line(lines: list[str]) -> str:
    return "\n".join([*lines, lines[-1][:-10]])


def end_with_zeros(lines: list[str]) -> str:
    return "\n".join([*lines, "\0" * 40])


def end_with_a_whole_line_that_is_wrong(lines: list[str]) -> str:
    return "\n".join([*lines, '{"line": 6, "kind": "answer"}'])


def end_with_another_sign_than_a_line_break(lines: list[str]) -> str:
    return "\n".join(lines) + "x"


def lose_the_first_order(lines: list[str]) -> str:
    return "\n".join([lines[0], *lines[3:]]) + "\n"


def lose_an_answer(lines: list[str]) -> str:
    renumbered = [lines[0], lines[1], lines[3].replace('"line": 4', '"line": 3')]
    return "\n".join(renumbered) + "\n"


def write_a_line_twice(lines: list[str]) -> str:
    return "\n".join([*lines, lines[-1]]) + "\n"


def use_a_key_twice(lines: list[str]) -> str:
    return "\n".join(lines).replace("monday buy XYZ", "monday buy ABC") + "\n"


def lose_the_first_line(lines: list[str]) -> str:
    renumbered = [
        line.replace(f'"line": {number + 1}', f'"line": {number}')
        for number, line in enumerate(lines[1:], start=1)
    ]
    return "\n".join(renumbered) + "\n"


def begin_with_another_number(lines: list[str]) -> str:
    return "\n".join([lines[0].replace('"line": 1', '"line": 2'), *lines[1:]]) + "\n"


def leave_an_empty_line(lines: list[str]) -> str:
    return "\n".join([*lines, ""]) + "\n"


def fill_with_zeros(lines: list[str]) -> str:
    return "\n".join([*lines, "\0" * 40]) + "\n"


def be_a_file_of_another_kind(lines: list[str]) -> str:
    return "\n".join(lines).replace('"kind": "ledger"', '"kind": "diary"') + "\n"


def come_from_a_later_version(lines: list[str]) -> str:
    return "\n".join(lines).replace('"version": 1', '"version": 2') + "\n"


def answer_another_order(lines: list[str]) -> str:
    return "\n".join([*lines[:2], lines[2].replace("ABC", "XYZ"), *lines[3:]]) + "\n"


def name_an_unknown_kind_of_claim(lines: list[str]) -> str:
    return "\n".join(lines).replace('"kind": "claim"', '"kind": "wish"') + "\n"


def name_an_unknown_kind_of_answer(lines: list[str]) -> str:
    return "\n".join(lines).replace('"kind": "answer"', '"kind": "guess"') + "\n"


def name_an_unknown_outcome(lines: list[str]) -> str:
    return "\n".join(lines).replace('"outcome": "sent"', '"outcome": "maybe"') + "\n"


def turn_a_string_into_a_number(lines: list[str]) -> str:
    return "\n".join(lines).replace('"quantity": "10"', '"quantity": 10') + "\n"


@pytest.mark.parametrize(
    "damage",
    [
        lose_everything,
        keep_half_of_the_first_line,
        end_with_a_stranger,
        end_with_half_of_another_line,
        end_with_zeros,
        end_with_a_whole_line_that_is_wrong,
        end_with_another_sign_than_a_line_break,
        lose_the_first_order,
        lose_an_answer,
        write_a_line_twice,
        use_a_key_twice,
        lose_the_first_line,
        begin_with_another_number,
        leave_an_empty_line,
        fill_with_zeros,
        be_a_file_of_another_kind,
        come_from_a_later_version,
        answer_another_order,
        name_an_unknown_kind_of_claim,
        name_an_unknown_kind_of_answer,
        name_an_unknown_outcome,
        turn_a_string_into_a_number,
    ],
)
def test_a_damaged_ledger_is_refused_and_left_alone(
    ledger: ClaimLedger,
    path: Path,
    damage: Callable[[list[str]], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The program has just started, so it does not know what was in the file before."""
    ledger.claim("monday buy ABC", ORDER)
    ledger.answer("monday buy ABC", Outcome.SENT, "81")
    ledger.claim("monday buy XYZ", ORDER)
    ledger.answer("monday buy XYZ", Outcome.SENT, "82")
    damaged = damage(path.read_text().splitlines())
    path.write_text(damaged)
    monkeypatch.setattr(ledger_module, "_SEEN", {})
    advice = "Each order that is missing after that would be sent again: note it with claim"
    with pytest.raises(LedgerError, match=advice):
        ledger.claim("tuesday buy ABC", ORDER)
    with pytest.raises(LedgerError, match=advice):
        ledger.open_claim()
    assert path.read_text() == damaged


def test_a_crash_after_any_byte_never_frees_an_order_that_may_have_left(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cut the file after every single byte, as a crash during a write would, and start again.

    An order leaves after the whole line of its claim is stored, and not before.
    """
    empty = path.read_bytes()
    ledger.claim("monday buy ABC", ORDER)
    claimed = path.read_bytes()
    ledger.answer("monday buy ABC", Outcome.SENT, "81")
    answered = path.read_bytes()
    for size in range(len(empty), len(answered) + 1):
        path.write_bytes(answered[:size])
        monkeypatch.setattr(ledger_module, "_SEEN", {})
        if size < len(claimed) - 1:  # without its line break the line is whole already
            assert ledger.claims() == {}
            assert path.read_bytes() == empty
            ledger.claim("monday buy ABC", ORDER)
        elif size < len(answered) - 1:
            with pytest.raises(AskTheBrokerError):
                ledger.claim("monday buy ABC", ORDER)
            assert path.read_bytes() == claimed
        else:
            with pytest.raises(AlreadyClaimedError):
                ledger.claim("monday buy ABC", ORDER)
            assert path.read_bytes() == answered


@pytest.mark.parametrize(
    ("lost", "words"), [(10, "monday buy ABC"), (1, "line break")], ids=["half a line", "its end"]
)
def test_the_file_is_not_repaired_without_a_word(
    ledger: ClaimLedger,
    path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    lost: int,
    words: str,
) -> None:
    ledger.claim("monday buy ABC", ORDER)
    path.write_bytes(path.read_bytes()[:-lost])
    monkeypatch.setattr(ledger_module, "_SEEN", {})
    with caplog.at_level(logging.WARNING):
        ledger.claims()
    assert words in caplog.text
    caplog.clear()
    ledger.claims()
    assert not caplog.text


@contextmanager
def room_for(size: int) -> Iterator[None]:
    """Let the system itself end every file at this size, in the middle of a line if need be."""
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, limits[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)


@pytest.mark.parametrize("bytes_left", [0, 1, 20, 100])
def test_when_the_disk_is_full_the_file_stays_as_it_was(
    ledger: ClaimLedger, path: Path, bytes_left: int
) -> None:
    before = path.read_bytes()
    with room_for(len(before) + bytes_left), pytest.raises(LedgerError, match="File too large"):
        ledger.claim("monday buy ABC", ORDER)
    assert path.read_bytes() == before
    ledger.claim("monday buy ABC", ORDER)
    claimed = path.read_bytes()
    with room_for(len(claimed) + bytes_left), pytest.raises(LedgerError, match="File too large"):
        ledger.answer("monday buy ABC", Outcome.SENT, "81")
    assert path.read_bytes() == claimed
    assert ledger.answer("monday buy ABC", Outcome.SENT, "81").outcome is Outcome.SENT


def test_half_a_line_that_could_not_be_taken_back_blocks_nothing(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> NoReturn:
        raise OSError(errno.EIO, "Input/output error")

    before = path.read_bytes()
    with monkeypatch.context() as drive, room_for(len(before) + 20):
        drive.setattr(os, "ftruncate", broken)
        with pytest.raises(LedgerError, match="File too large"):
            ledger.claim("monday buy ABC", ORDER)
    assert len(path.read_bytes()) == len(before) + 20
    ledger.claim("monday buy ABC", ORDER)


def test_a_second_process_waits_for_the_lock_and_then_gives_up(
    ledger: ClaimLedger, path: Path
) -> None:
    with path.open("rb") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        with pytest.raises(LedgerError, match="in use"):
            ClaimLedger(path, wait_seconds=0.05).claim("monday buy ABC", ORDER)
    ledger.claim("monday buy ABC", ORDER)


def test_while_one_program_is_sending_the_others_wait(ledger: ClaimLedger, path: Path) -> None:
    other = ClaimLedger(path, wait_seconds=0.05)
    with ledger.sending():
        with pytest.raises(StillSendingError, match="is at work with this ledger") as caught:
            other.open_claim()
        assert caught.value.claim is None
        claim = ledger.claim("monday buy ABC", ORDER)
        for ask in (
            other.open_claim,
            lambda: other.claim("monday buy XYZ", ORDER),
            lambda: other.answer(
                "monday buy ABC", Outcome.NOT_SENT, "the broker has no such order"
            ),
        ):
            with pytest.raises(StillSendingError, match="still sending the order") as caught:
                ask()
            assert caught.value.claim == claim
        assert other.claims() == {claim.key: claim}
        assert ledger.open_claim() == claim
    assert other.open_claim() == claim
    other.answer("monday buy ABC", Outcome.NOT_SENT, "the broker has no such order")


def test_a_new_ledger_waits_for_a_program_that_is_sending_with_the_old_one(
    ledger: ClaimLedger, path: Path
) -> None:
    """A person took the ledger for lost, and that program has not come to its end yet."""
    with ledger.sending():
        path.unlink()
        ClaimLedger.create(path)
        with pytest.raises(StillSendingError):
            ClaimLedger(path, wait_seconds=0).claim("monday buy ABC", ORDER)
    ClaimLedger(path).claim("monday buy ABC", ORDER)


def test_another_thread_with_the_same_ledger_waits_as_well(path: Path) -> None:
    ClaimLedger.create(path)
    ledger = ClaimLedger(path, wait_seconds=0.05)
    heard: list[object] = []

    def ask() -> None:
        try:
            ledger.open_claim()
        except StillSendingError as error:
            heard.append(error.claim)

    with ledger.sending():
        claim = ledger.claim("monday buy ABC", ORDER)
        other = threading.Thread(target=ask)
        other.start()
        other.join()
        ledger.answer("monday buy ABC", Outcome.SENT, "81")
    assert heard == [claim]


needs_fork = pytest.mark.skipif(not hasattr(os, "fork"), reason="this system has no fork")
# Python warns when a process with threads forks. The children here do next to nothing.
fork_is_meant = pytest.mark.filterwarnings("ignore:This process .* is multi-threaded")


def fork(program: Callable[[], object]) -> int:
    """Copy this process, with all its open files, and let the copy run this and nothing else."""
    child = os.fork()
    if child == 0:
        try:
            program()
        finally:
            os._exit(0)
    return child


@contextmanager
def a_child_that_lives_on() -> Iterator[None]:
    """Make a child process that has every open file of this one, and end it after the block."""
    child = fork(lambda: time.sleep(60))
    try:
        yield
    finally:
        os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)


@needs_fork
@fork_is_meant
@pytest.mark.parametrize("error", [None, ConnectionResetError])
def test_after_the_answer_a_child_process_does_not_keep_the_lock(
    ledger: ClaimLedger, path: Path, error: type[Exception] | None
) -> None:
    """To close the file is not enough, however the block ends."""
    with ExitStack() as child:
        with suppress(ConnectionResetError), ledger.sending():
            ledger.claim("monday buy ABC", ORDER)
            child.enter_context(a_child_that_lives_on())
            ledger.answer("monday buy ABC", Outcome.NOT_SENT, "the broker refused it")
            if error is not None:
                raise error
        ClaimLedger(path, wait_seconds=0).claim("monday buy XYZ", ORDER)


@needs_fork
@fork_is_meant
def test_a_block_without_a_claim_of_its_own_frees_the_lock(ledger: ClaimLedger, path: Path) -> None:
    """Nothing left in this block, so none of its child processes can be sending."""
    claim = ledger.claim("monday buy ABC", ORDER)
    with ExitStack() as child:
        with ledger.sending():
            child.enter_context(a_child_that_lives_on())
        ClaimLedger(path, wait_seconds=0).answer(claim.key, Outcome.NOT_SENT, "not there")


@needs_fork
@fork_is_meant
def test_a_child_process_from_the_middle_of_a_claim_does_not_keep_the_file(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another thread can start one at any moment. The ledger has to stay readable."""
    with ExitStack() as child:
        monkeypatch.setattr(
            _durable, "flush", lambda _: child.enter_context(a_child_that_lives_on())
        )
        claim = ledger.claim("monday buy ABC", ORDER)
        assert ClaimLedger(path, wait_seconds=0).claims() == {claim.key: claim}


@needs_fork
@fork_is_meant
def test_a_child_process_that_is_done_does_not_free_the_lock(
    ledger: ClaimLedger, path: Path
) -> None:
    """Its parent is still sending, and "not sent" would be wrong a moment later."""
    with ExitStack() as block:
        block.enter_context(ledger.sending())
        os.waitpid(fork(block.close), 0)
        ledger.claim("monday buy ABC", ORDER)
        os.waitpid(fork(block.close), 0)
        with pytest.raises(StillSendingError):
            ClaimLedger(path, wait_seconds=0).open_claim()


def the_error_leaves_the_block(ledger: ClaimLedger, send: Callable[[], object]) -> None:
    with suppress(TimeoutError), ledger.sending():
        ledger.claim("monday buy ABC", ORDER)
        send()


def the_error_is_caught_in_the_block(ledger: ClaimLedger, send: Callable[[], object]) -> None:
    with ledger.sending():
        ledger.claim("monday buy ABC", ORDER)
        with suppress(TimeoutError):
            send()


@needs_fork
@fork_is_meant
@pytest.mark.parametrize("who_asks", ["another program", "the same program"])
@pytest.mark.parametrize(
    "send_in_a_block", [the_error_leaves_the_block, the_error_is_caught_in_the_block]
)
def test_a_child_that_a_failed_send_left_behind_may_still_be_sending(
    path: Path, send_in_a_block: Callable[[ClaimLedger, Callable[[], object]], None], who_asks: str
) -> None:
    """A usual time limit: the request runs in a child, and its parent stops waiting for it."""
    ClaimLedger.create(path)
    first = ClaimLedger(path, wait_seconds=0)
    asks = first if who_asks == "the same program" else ClaimLedger(path, wait_seconds=0)
    with ExitStack() as child:

        def give_up() -> NoReturn:
            child.enter_context(a_child_that_lives_on())
            raise TimeoutError

        send_in_a_block(first, give_up)
        with pytest.raises(StillSendingError, match=r"a child process of it .* lsof names it"):
            asks.answer("monday buy ABC", Outcome.NOT_SENT, "the broker has no such order")
    asks.answer("monday buy ABC", Outcome.NOT_SENT, "the broker has no such order")


def test_there_is_no_block_inside_of_a_block(ledger: ClaimLedger) -> None:
    """The outer one could catch an error of the inner one, and answer without waiting."""
    with ledger.sending():
        with pytest.raises(RuntimeError, match="call send_once without a block"), ledger.sending():
            pass
        ledger.claim("monday buy ABC", ORDER)
    assert ledger.open_claim() is not None


@pytest.fixture
def link(tmp_path: Path, path: Path) -> Path:
    """Return a second name for the ledger, in another directory."""
    link = tmp_path / "another directory" / "ledger"
    link.parent.mkdir()
    link.symlink_to(path)
    return link


def test_a_ledger_with_two_names_has_one_second_lock(ledger: ClaimLedger, link: Path) -> None:
    """With one for each name a program could note "not sent" while another one is sending."""
    with ledger.sending():
        claim = ledger.claim("monday buy ABC", ORDER)
        with pytest.raises(StillSendingError) as caught:
            ClaimLedger(link, wait_seconds=0).answer(claim.key, Outcome.NOT_SENT, "not there")
    assert caught.value.claim == claim
    assert ClaimLedger(link).open_claim() == claim


def test_a_new_ledger_begins_where_the_link_leads(
    path: Path, second_lock: Path, link: Path
) -> None:
    ClaimLedger.create(link).claim("monday buy ABC", ORDER)
    assert ClaimLedger(path).open_claim() is not None
    assert second_lock.exists()
    assert list(link.parent.iterdir()) == [link]


def lead(link: Path, to: Path) -> None:
    """Make the link lead somewhere else."""
    link.unlink()
    link.symlink_to(to)


def move(path: Path, to: Path) -> None:
    """Move the ledger and the empty file next to it."""
    for end in ("", ".sending"):
        Path(f"{path}{end}").rename(f"{to}{end}")


def every_step(ledger: ClaimLedger) -> list[Callable[[], object]]:
    return [
        lambda: ledger.claim("monday buy ABC", ORDER),
        lambda: ledger.answer("monday buy ABC", Outcome.NOT_SENT, "not there"),
        ledger.open_claim,
        ledger.claims,
    ]


def test_a_program_stops_when_the_link_leads_to_another_file(
    ledger: ClaimLedger, path: Path, link: Path
) -> None:
    """With the old file it could send an order that is noted in the new one already."""
    running, elsewhere = ClaimLedger(link), path.with_name("ledger on another disk")
    ClaimLedger.create(elsewhere)
    lead(link, elsewhere)
    for step in every_step(running):
        with pytest.raises(LedgerError, match=re.escape(f"{link} leads to {elsewhere}, but when")):
            step()
    assert ledger.claims() == ClaimLedger(elsewhere).claims() == {}


def test_a_link_that_changes_during_a_send_is_noticed_by_the_answer(
    ledger: ClaimLedger, path: Path, link: Path
) -> None:
    """The order has left, and the file with its claim is no longer the one that all others read."""
    running, elsewhere = ClaimLedger(link), path.with_name("ledger on another disk")
    ClaimLedger.create(elsewhere)
    with running.sending():
        claim = running.claim("monday buy ABC", ORDER)
        lead(link, elsewhere)
        with pytest.raises(LedgerError, match="noted only in the old file would be sent again"):
            running.answer(claim.key, Outcome.SENT, "the broker calls it 1")
    assert ledger.open_claim() == claim


def test_after_a_move_the_link_is_named_and_not_a_lost_file(
    ledger: ClaimLedger, path: Path, link: Path
) -> None:
    """The old file is missing then, too. But "look for the lost file" is the wrong advice."""
    ledger.claim("monday buy ABC", ORDER)
    running, moved = ClaimLedger(link), path.with_name("moved")
    move(path, moved)
    lead(link, moved)
    for step in every_step(running):
        with pytest.raises(LedgerError, match=re.escape(f"{link} leads to {moved}, but when")):
            step()


def test_a_move_while_a_program_waits_for_the_lock_is_not_a_lost_file_either(
    path: Path, link: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    running, moved, real_lock = ClaimLedger.create(link), path.with_name("moved"), _durable.lock

    def move_first(descriptor: int, *, wait_seconds: float) -> None:
        monkeypatch.undo()
        move(path, moved)
        lead(link, moved)
        real_lock(descriptor, wait_seconds=wait_seconds)

    monkeypatch.setattr(_durable, "lock", move_first)
    with pytest.raises(LedgerError, match=re.escape(f"{link} leads to {moved}, but when")):
        running.open_claim()


def test_a_link_that_leads_to_itself_is_a_ledger_error(ledger: ClaimLedger, link: Path) -> None:
    """``Path.resolve`` raises a RuntimeError here up to Python 3.12, and nothing later."""
    running = ClaimLedger(link)
    lead(link, Path(link.name))
    new: list[Callable[[], object]] = [lambda: ClaimLedger(link), lambda: ClaimLedger.create(link)]
    for step in every_step(running) + new:
        with pytest.raises(LedgerError, match=f"cannot be looked at, .*{os.strerror(errno.ELOOP)}"):
            step()
    assert ledger.claims() == {}


@pytest.mark.skipif(os.geteuid() == 0, reason="root may look into every directory")
def test_a_link_that_cannot_be_looked_at_does_not_lead_elsewhere(path: Path, link: Path) -> None:
    """The directory of the link cannot be read for a moment, and nothing has moved."""
    running = ClaimLedger.create(link)
    link.parent.chmod(0)
    try:
        for step in every_step(running):
            with pytest.raises(LedgerError, match=r"ledger cannot be looked at, .*Permission den"):
                step()
    finally:
        link.parent.chmod(0o700)
    running.claim("monday buy ABC", ORDER)
    assert ClaimLedger(path).open_claim() is not None


def test_without_the_second_lock_nothing_can_be_claimed(
    ledger: ClaimLedger, second_lock: Path
) -> None:
    second_lock.unlink()
    second_lock.mkdir()
    with pytest.raises(LedgerError, match="cannot be used"):
        ledger.claim("monday buy ABC", ORDER)
    assert ledger.claims() == {}


def test_a_second_lock_that_was_deleted_during_a_send_is_missed(
    ledger: ClaimLedger, path: Path, second_lock: Path
) -> None:
    """The empty file looks like a leftover of a crash, and one program is still sending.

    With a new file in its place the other one could note "not sent" for an order on its way.
    """
    other = ClaimLedger(path, wait_seconds=0.05)
    with ledger.sending():
        ledger.claim("monday buy ABC", ORDER)
        second_lock.unlink()
        for ask in (
            other.open_claim,
            lambda: other.claim("monday buy XYZ", ORDER),
            lambda: other.answer(
                "monday buy ABC", Outcome.NOT_SENT, "the broker has no such order"
            ),
        ):
            with pytest.raises(LedgerError, match=r"jsonl\.sending is missing.*Make sure"):
                ask()
        ledger.answer("monday buy ABC", Outcome.SENT, "81")
    second_lock.touch()
    assert other.open_claim() is None


def test_a_second_lock_that_was_replaced_meanwhile_does_not_count(
    ledger: ClaimLedger, second_lock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put_a_copy_in_its_place(second_lock, "lock", monkeypatch)
    with pytest.raises(LedgerError, match=r"jsonl\.sending was replaced"):
        ledger.claim("monday buy ABC", ORDER)


def test_an_error_of_the_caller_ends_the_sending_and_stays_what_it_was(
    ledger: ClaimLedger, path: Path
) -> None:
    with pytest.raises(ConnectionResetError), ledger.sending():
        raise ConnectionResetError
    assert ClaimLedger(path, wait_seconds=0).open_claim() is None


def put_a_copy_in_its_place(path: Path, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the file by a copy when the ledger takes this step, as a restored backup does."""
    real_step = getattr(_durable, step)

    def replace_the_file(descriptor: int, **arguments: float) -> None:
        copy = path.with_suffix(".old")
        copy.write_bytes(path.read_bytes())
        copy.replace(path)
        real_step(descriptor, **arguments)

    monkeypatch.setattr(_durable, step, replace_the_file)


@pytest.mark.parametrize("step", ["lock", "flush"], ids=["before it is read", "after the claim"])
def test_a_ledger_that_was_replaced_meanwhile_is_refused(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    ledger.claim("monday buy ABC", ORDER)
    ledger.answer("monday buy ABC", Outcome.SENT, "81")
    put_a_copy_in_its_place(path, step, monkeypatch)
    with pytest.raises(LedgerError, match=r"was replaced .*An old copy .* lacks the newest orders"):
        ledger.claim("tuesday buy ABC", ORDER)


def test_a_file_that_is_no_longer_the_ledger_gets_no_new_line(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    moved, before = path.with_suffix(".moved"), path.read_bytes()
    moved.hardlink_to(path)
    put_a_copy_in_its_place(path, "lock", monkeypatch)
    with pytest.raises(LedgerError, match="was replaced"):
        ledger.claim("monday buy ABC", ORDER)
    assert moved.read_bytes() == before


def note(path: Path, *keys: str) -> None:
    for key in keys:
        ClaimLedger(path).claim(key, ORDER)
        ClaimLedger(path).answer(key, Outcome.SENT, "81")


def test_a_program_that_misses_an_order_goes_on_when_it_is_noted_again(
    path: Path, ledger: ClaimLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The text names the newest order that is missing. The others are missed as well."""
    old_copy = path.read_bytes()
    note(path, "monday buy ABC", "monday buy XYZ")
    path.write_bytes(old_copy)
    for step in every_step(ClaimLedger(path)):
        with pytest.raises(LedgerError, match=r"lacks the order 'monday buy XYZ', and .* An old c"):
            step()
    assert path.read_bytes() == old_copy

    with monkeypatch.context() as another_program:
        another_program.setattr(ledger_module, "_SEEN", {})
        note(path, "monday buy XYZ")
    with pytest.raises(LedgerError, match="lacks the order 'monday buy ABC'"):
        ledger.claims()
    with monkeypatch.context() as another_program:
        another_program.setattr(ledger_module, "_SEEN", {})
        note(path, "monday buy ABC")
    assert ledger.claim("tuesday buy ABC", ORDER) == ledger.open_claim()


def test_an_old_copy_that_is_put_back_during_a_send_is_noticed_as_well(
    ledger: ClaimLedger, path: Path
) -> None:
    """The program has never read its claim in the file, but it has written it there."""
    old_copy = path.read_bytes()
    with ledger.sending():
        ledger.claim("monday buy ABC", ORDER)
        path.write_bytes(old_copy)
        with pytest.raises(LedgerError, match="lacks the order 'monday buy ABC'"):
            ledger.answer("monday buy ABC", Outcome.SENT, "81")
    with pytest.raises(LedgerError, match="lacks the order 'monday buy ABC'"):
        ledger.claim("monday buy ABC", ORDER)


def test_a_new_ledger_owes_nothing_to_an_old_one_at_the_same_place(
    ledger: ClaimLedger, path: Path, second_lock: Path
) -> None:
    """A person has said that this is a new account. That is what create is for."""
    ledger.claim("monday buy ABC", ORDER)
    path.unlink()
    second_lock.unlink()
    assert ClaimLedger.create(path).claims() == {}
    ledger.claim("monday buy ABC", ORDER)


def test_the_claims_belong_to_the_caller(ledger: ClaimLedger) -> None:
    """What the caller puts in or takes out is not missing in the file."""
    ledger.claim("monday buy ABC", ORDER)
    claims = ledger.claims()
    claims["an order of his own"] = claims.pop("monday buy ABC")
    assert list(ledger.claims()) == ["monday buy ABC"]


def test_a_ledger_that_was_removed_meanwhile_is_not_read(
    ledger: ClaimLedger, monkeypatch: pytest.MonkeyPatch, path: Path
) -> None:
    """Without this check the answer would be "no claims", from a file that is gone."""
    monkeypatch.setattr(_durable, "lock", lambda *_, **__: path.unlink())
    with pytest.raises(LedgerError, match="missing"):
        ledger.claims()


def test_a_claim_that_cannot_be_stored_is_an_error(
    ledger: ClaimLedger, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> NoReturn:
        raise OSError(errno.EIO, "Input/output error")

    before = path.read_bytes()
    with monkeypatch.context() as drive:
        drive.setattr(_durable, "flush", broken)
        with pytest.raises(LedgerError, match="Input/output error"):
            ledger.claim("monday buy ABC", ORDER)
    assert path.read_bytes() == before
