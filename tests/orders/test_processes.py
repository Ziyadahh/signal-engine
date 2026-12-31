"""Real processes: some are killed in the middle of an order, and two race for the same order.

Others run on while somebody makes the link to their ledger lead to another file.
"""

from __future__ import annotations

import multiprocessing
import re
import shutil
import signal
import time
from collections import Counter
from collections.abc import Callable
from contextlib import suppress
from multiprocessing.connection import Connection
from multiprocessing.context import SpawnProcess
from pathlib import Path
from typing import get_args

import numpy as np
import pytest

from signal_engine.orders import (
    AskTheBrokerError,
    ClaimLedger,
    Outcome,
    StillSendingError,
    send_once,
)
from tests.orders.made_up_broker import (
    Habit,
    MadeUpBroker,
    Moment,
    ask_for_the_open_claim,
    order,
    race,
    send_and_hang,
    send_until_killed,
    take_turns,
)

SPAWN = multiprocessing.get_context("spawn")


def start(program: Callable[..., None], *arguments: object) -> tuple[SpawnProcess, Connection]:
    """Start a program in a process of its own, and return it with the pipe on which it reports.

    It ends with this process at the latest, also when a test fails in the middle.
    """
    listen, tell = SPAWN.Pipe(duplex=False)
    process = SPAWN.Process(target=program, args=(*arguments, tell), daemon=True)
    process.start()
    tell.close()  # now recv() fails, and does not wait for ever, when the program dies too early
    return process, listen


@pytest.mark.parametrize("moment", ["before the broker has it", "after the broker has it"])
def test_after_a_kill_the_broker_is_asked_and_nothing_is_sent_again(
    tmp_path: Path, moment: Moment
) -> None:
    """The two moments leave the same file behind. Only the broker can tell them apart."""
    path, book = tmp_path / "orders.jsonl", tmp_path / "book"
    ledger, broker = ClaimLedger.create(path), MadeUpBroker(book)
    program, listen = start(send_and_hang, path, book, "monday", moment)
    assert listen.recv() == "the order is on its way"
    program.kill()
    program.join(timeout=60)
    assert program.exitcode == -signal.SIGKILL
    arrived = broker.received()

    for key in ("monday", "tuesday"):
        with pytest.raises(AskTheBrokerError, match="Ask the broker") as caught:
            send_once(ledger, order(key), broker.send)
        assert caught.value.claim.key == "monday"
        assert caught.value.claim.process == program.pid
    assert broker.received() == arrived

    outcome = Outcome.SENT if arrived else Outcome.NOT_SENT
    ledger.answer("monday", outcome, "looked into the order book of the broker")
    send_once(ledger, order("tuesday"), broker.send)
    assert broker.received() == [*arrived, "tuesday"]


def test_nothing_is_noted_about_an_order_while_its_program_is_alive(tmp_path: Path) -> None:
    """The broker does not know the order yet. "Not sent" would be wrong a moment later."""
    path, book = tmp_path / "orders.jsonl", tmp_path / "book"
    ClaimLedger.create(path)
    ledger, broker = ClaimLedger(path, wait_seconds=0.05), MadeUpBroker(book)
    program, listen = start(send_and_hang, path, book, "monday", "before the broker has it")
    assert listen.recv() == "the order is on its way"
    assert broker.received() == []
    for ask in (
        ledger.open_claim,
        lambda: ledger.answer("monday", Outcome.NOT_SENT, "the broker has no such order"),
        lambda: send_once(ledger, order("tuesday"), broker.send),
    ):
        with pytest.raises(StillSendingError, match=f"process {program.pid} on "):
            ask()
    program.kill()
    program.join(timeout=60)
    claim = ledger.open_claim()
    assert claim is not None
    ledger.answer(claim.key, Outcome.NOT_SENT, "the broker has no such order")


def test_a_copy_of_the_ledger_in_another_process_does_not_have_the_lock(tmp_path: Path) -> None:
    """The main thread can have the same number in every process, and the copy remembers it."""
    path = tmp_path / "orders.jsonl"
    ClaimLedger.create(path)
    ledger = ClaimLedger(path, wait_seconds=0.05)
    with ledger.sending():
        ledger.claim("monday", {"symbol": "ABC"})
        _, listen = start(ask_for_the_open_claim, ledger)
        assert "another process or thread is still sending the order 'monday'" in listen.recv()


def test_a_program_that_dies_again_and_again_never_sends_an_order_twice(tmp_path: Path) -> None:
    """It is killed at random moments, and every new start tries all orders from the first on."""
    path, book = tmp_path / "orders.jsonl", tmp_path / "book"
    ledger, broker = ClaimLedger.create(path), MadeUpBroker(book)
    questions = 0
    for moment in np.random.default_rng(3).uniform(0, 0.03, 12):
        program, listen = start(send_until_killed, path, book)
        listen.recv()
        time.sleep(moment)
        program.kill()
        program.join(timeout=60)
        assert program.exitcode == -signal.SIGKILL
        claim = ledger.open_claim()
        if claim is not None:
            questions += 1
            arrived = claim.key in broker.received()
            outcome = Outcome.SENT if arrived else Outcome.NOT_SENT
            ledger.answer(claim.key, outcome, "looked into the order book of the broker")
    assert questions > 0, "it was never killed in the middle of an order"
    sent = [key for key, claim in ledger.claims().items() if claim.outcome is Outcome.SENT]
    assert broker.received() == sent


def test_two_processes_never_send_the_same_order(tmp_path: Path) -> None:
    path, book = tmp_path / "orders.jsonl", tmp_path / "book"
    keys = [f"order {number}" for number in range(40)]
    ClaimLedger.create(path)
    both_are_ready = SPAWN.Barrier(2)
    programs = [start(race, path, book, keys, both_are_ready) for _ in range(2)]
    sent = [key for _, listen in programs for key in listen.recv()]
    for program, _ in programs:
        program.join(timeout=60)
        assert program.exitcode == 0
    assert Counter(MadeUpBroker(book).received()) == Counter(keys)
    assert Counter(sent) == Counter(keys)
    assert {claim.outcome for claim in ClaimLedger(path).claims().values()} == {Outcome.SENT}


def lead(link: Path, to: Path) -> None:
    """Make the link lead somewhere else."""
    link.unlink()
    link.symlink_to(to)


def run_to_its_end(ledger: Path, book: Path, *keys: str) -> list[str]:
    """Start a program as on any other day, and return what it says about its orders."""
    alone = SPAWN.Barrier(1)
    program, listen = start(take_turns, ledger, "opens the ledger once", book, keys, alone)
    said = []
    with suppress(EOFError):
        while True:
            said.append(listen.recv())
    program.join(timeout=60)
    assert program.exitcode == 0
    return said


def answer_the_open_claim(ledger: ClaimLedger, broker: MadeUpBroker) -> None:
    """Ask the broker, as every AskTheBrokerError says, and note the answer."""
    claim = ledger.open_claim()
    if claim is not None:
        outcome = Outcome.SENT if claim.key in broker.received() else Outcome.NOT_SENT
        ledger.answer(claim.key, outcome, "looked into the order book of the broker")


def note_the_orders_of(new: Path, old: Path, broker: MadeUpBroker) -> None:
    """Note in the old ledger what only the new one knows."""
    ledger = ClaimLedger(old)
    answer_the_open_claim(ledger, broker)
    if new.exists():
        for key, claim in ClaimLedger(new).claims().items():
            if key not in ledger.claims():
                ledger.claim(key, claim.order)
                ledger.answer(key, Outcome(str(claim.outcome)), claim.evidence)


def do_what_the_text_says(text: str, way: str, link: Path, broker: MadeUpBroker) -> None:
    """Go through the text of the error, and take every path from it, and every step in its order.

    Every program has come to its end by now. The text asks for that first.
    """
    found = re.search(
        r"leads to (\S+), but when this program started it led to (\S+)\. Stop every program and "
        r"start none yet: an order that is noted only in the old file would be sent again\. If the "
        r"new file has orders of its own, note them in the old one as well with claim\(\) and "
        r"answer\(\), under the same keys\. Then (let the link lead back), or "
        r"(move the old file) to (\S+) and its \.sending file to (\S+), "
        r"and start every program again$",
        text,
    )
    assert found is not None, text
    now, before, back, forward, for_the_file, for_the_lock = found.groups()

    note_the_orders_of(Path(now), Path(before), broker)
    if way == back:
        lead(link, Path(before))
    else:
        assert way == forward
        Path(before).replace(for_the_file)
        Path(f"{before}.sending").replace(for_the_lock)


@pytest.mark.parametrize("way", ["let the link lead back", "move the old file"])
@pytest.mark.parametrize(
    ("moment", "new_file"),
    [
        ("between two orders", "is a new ledger"),
        ("between two orders", "is used by another program"),
        ("in the middle of an order", "is an old copy"),
        ("in the middle of an order", "is missing"),
    ],
)
def test_who_does_what_the_text_about_the_link_says_sends_nothing_twice(
    tmp_path: Path, way: str, moment: str, new_file: str
) -> None:
    """The order of Monday is noted only in the old file, whether it is finished or still open.

    An earlier text said "look for an open claim in the old one, and then start every program
    again". Who did that sent the order of Monday twice.
    """
    link, old, new, book = (tmp_path / name for name in ("link", "old", "new", "book"))
    link.symlink_to(old)
    ClaimLedger.create(link)
    if new_file == "is an old copy":
        for end in ("", ".sending"):
            shutil.copy(f"{old}{end}", f"{new}{end}")
    elif new_file != "is missing":
        ClaimLedger.create(new)

    turn = SPAWN.Barrier(2)
    keys = ["monday", "tuesday"]
    program, listen = start(take_turns, link, "opens the ledger once", book, keys, turn)
    turn.wait(timeout=60)
    assert listen.recv() == "monday is on its way"
    if moment == "in the middle of an order":
        lead(link, new)
        turn.wait(timeout=60)
        assert re.match("AskTheBrokerError: The broker calls it 81, but the ledger", listen.recv())
    else:
        turn.wait(timeout=60)
        assert listen.recv() == "monday is sent and noted"
        lead(link, new)
    if new_file == "is used by another program":
        assert run_to_its_end(link, book, "wednesday")[-1] == "wednesday is sent and noted"
    turn.wait(timeout=60)
    text = listen.recv()
    assert text.startswith("LedgerError: ")
    program.join(timeout=60)

    broker = MadeUpBroker(book)
    do_what_the_text_says(text, way, link, broker)
    run_to_its_end(link, book, "monday", "tuesday", "wednesday")
    assert sorted(broker.received()) == ["monday", "tuesday", "wednesday"]


@pytest.mark.parametrize("place", ["where the link leads now", "an archive"])
@pytest.mark.parametrize("left_behind", ["nothing", "a link"])
def test_who_moved_the_old_file_away_is_told_what_to_do_as_well(
    tmp_path: Path, place: str, left_behind: str
) -> None:
    """There is no old file to move any more, at most a link in its place.

    An earlier text said "move the old file" here too. Who did that with ``mv`` put the link in the
    place of the ledger, and all its orders were lost. The archive is the case of a new file for a
    new year: the orders of the old one have to come along.
    """
    link, old, new, archive, book = (
        tmp_path / name for name in ("link", "old", "new", "archive", "book")
    )
    link.symlink_to(old)
    ClaimLedger.create(link)
    turn = SPAWN.Barrier(2)
    keys = ["monday", "tuesday"]
    program, listen = start(take_turns, link, "opens the ledger once", book, keys, turn)
    turn.wait(timeout=60)
    turn.wait(timeout=60)
    assert [listen.recv(), listen.recv()] == ["monday is on its way", "monday is sent and noted"]
    target = new if place == "where the link leads now" else archive
    for end in ("", ".sending"):
        Path(f"{old}{end}").rename(f"{target}{end}")
        if left_behind == "a link":
            Path(f"{old}{end}").symlink_to(f"{target}{end}")
    if place == "an archive":
        ClaimLedger.create(new)
    lead(link, new)
    if place == "an archive":
        assert run_to_its_end(link, book, "wednesday")[-1] == "wednesday is sent and noted"
    turn.wait(timeout=60)
    text = listen.recv()
    program.join(timeout=60)

    assert text == (
        f"LedgerError: {link} leads to {new}, but when this program started it led to {old}, and "
        "that file is not there any more. Stop every program and start none yet: an order that is "
        "noted only in the old file would be sent again. Look whether the new file has every order "
        "of the old one, also the newest. If not, find the old file, note in it with claim() and "
        "answer() what only the new one has, under the same keys, and move it to "
        f"{new}. Then start every program again"
    )
    if place == "an archive":
        note_the_orders_of(new, archive, MadeUpBroker(book))
        archive.replace(new)
    run_to_its_end(link, book, "monday", "tuesday", "wednesday")
    assert sorted(MadeUpBroker(book).received()) == ["monday", "tuesday", "wednesday"]


def note_what_the_broker_has(path: Path, broker: MadeUpBroker) -> None:
    """Note in this ledger each order that is missing there, as the text about it says."""
    ledger = ClaimLedger(path)
    for key in broker.received():
        if key in ledger.claims():
            continue
        ledger.claim(key, {"symbol": "ABC", "side": "buy", "quantity": "10"})
        ledger.answer(key, Outcome.SENT, "looked into the order book of the broker")


def test_who_puts_back_an_old_copy_as_the_text_says_sends_nothing_twice(tmp_path: Path) -> None:
    """The ledger is lost, and the copy of last night does not know the order of Monday.

    An earlier text said only "note them in it". Who noted the order in words of his own, and not
    under its key, sent it twice.
    """
    path, copy, book = (tmp_path / name for name in ("ledger", "copy", "book"))
    ClaimLedger.create(path)
    shutil.copy(path, copy)
    run_to_its_end(path, book, "monday")
    path.unlink()
    (text,) = run_to_its_end(path, book, "monday")
    assert text.startswith(
        f"LedgerError: {path} is missing. Look for the lost file first. An old copy of the ledger "
        "lacks the newest orders, and they would be sent again: note each of them in it with "
        "claim() and answer(), under the same key, before any program starts. "
    )

    shutil.copy(copy, path)
    note_what_the_broker_has(path, MadeUpBroker(book))
    run_to_its_end(path, book, "monday", "tuesday")
    assert MadeUpBroker(book).received() == ["monday", "tuesday"]


@pytest.mark.parametrize("repair", ["the lines are taken out", "a new ledger is made"])
def test_who_repairs_a_damaged_ledger_as_the_text_says_sends_nothing_twice(
    tmp_path: Path, repair: str
) -> None:
    """Somebody has joined two ledgers with an editor, and the first one is refused now.

    An earlier text said only that a line cannot be trusted. Who took the new lines out again, and
    started the program, sent the order of Tuesday twice.
    """
    path, second, book = (tmp_path / name for name in ("ledger", "second", "book"))
    for ledger, key in ((path, "monday"), (second, "tuesday")):
        ClaimLedger.create(ledger)
        run_to_its_end(ledger, book, key)
    whole = path.read_text()
    path.write_text(whole + second.read_text())
    (text,) = run_to_its_end(path, book, "monday")
    assert text == (
        f"LedgerError: line 4 of {path} cannot be trusted: line is 1 and should be 4. Keep a copy "
        "of the file before you repair it or make a new one. Each order that is missing after "
        "that would be sent again: note it with claim() and answer(), under the same key, before "
        "any program starts"
    )

    if repair == "the lines are taken out":
        path.write_text(whole)
    else:
        path.unlink()
        Path(f"{path}.sending").unlink()
        ClaimLedger.create(path)
    note_what_the_broker_has(path, MadeUpBroker(book))
    run_to_its_end(path, book, "monday", "tuesday", "wednesday")
    assert MadeUpBroker(book).received() == ["monday", "tuesday", "wednesday"]


def test_an_old_copy_that_came_back_without_its_second_file_is_named_too(tmp_path: Path) -> None:
    """The backup did not have the empty file, because it looks like a leftover.

    An earlier text said only "put an empty file there". Who did that, and started every program
    again, sent the order of Monday twice.
    """
    path, copy, book = (tmp_path / name for name in ("ledger", "copy", "book"))
    second_file = Path(f"{path}.sending")
    ClaimLedger.create(path)
    shutil.copy(path, copy)
    run_to_its_end(path, book, "monday")
    second_file.unlink()
    shutil.copy(copy, path)
    (text,) = run_to_its_end(path, book, "monday")
    assert text == (
        f"LedgerError: {second_file} is missing, so it is unknown whether a program is sending "
        "just now. Make sure that none is, and put an empty file there. An old copy of the ledger "
        "lacks the newest orders, and they would be sent again: note each of them in it with "
        "claim() and answer(), under the same key, before any program starts"
    )

    second_file.touch()
    note_what_the_broker_has(path, MadeUpBroker(book))
    run_to_its_end(path, book, "monday", "tuesday")
    assert MadeUpBroker(book).received() == ["monday", "tuesday"]


@pytest.mark.parametrize("habit", get_args(Habit))
def test_a_program_that_runs_keeps_to_its_first_ledger(tmp_path: Path, habit: Habit) -> None:
    """It asks for the order of Monday again, as a program does that looks once a minute.

    A program that opened the ledger again for each order did not see that the link had changed.
    It found no claim in the new file, and sent the order of Monday twice.
    """
    link, new, book = (tmp_path / name for name in ("link", "new", "book"))
    link.symlink_to(tmp_path / "old")
    ClaimLedger.create(link)
    ClaimLedger.create(new)
    turn = SPAWN.Barrier(2)
    program, listen = start(take_turns, link, habit, book, ["monday", "monday"], turn)
    turn.wait(timeout=60)
    turn.wait(timeout=60)
    assert [listen.recv(), listen.recv()] == ["monday is on its way", "monday is sent and noted"]
    lead(link, new)
    turn.wait(timeout=60)
    assert listen.recv().startswith(f"LedgerError: {link} leads to {new}, but when this program")
    program.join(timeout=60)
    assert MadeUpBroker(book).received() == ["monday"]


@pytest.mark.parametrize("habit", get_args(Habit))
def test_a_program_that_runs_notices_that_an_old_copy_was_put_back(
    tmp_path: Path, habit: Habit
) -> None:
    """The copy of last night does not know the order of Monday, but the program does.

    A program that read only what the file said now sent the order of Monday twice.
    """
    path, copy, book = (tmp_path / name for name in ("ledger", "copy", "book"))
    ClaimLedger.create(path)
    shutil.copy(path, copy)
    turn = SPAWN.Barrier(2)
    program, listen = start(take_turns, path, habit, book, ["monday", "monday"], turn)
    turn.wait(timeout=60)
    turn.wait(timeout=60)
    assert [listen.recv(), listen.recv()] == ["monday is on its way", "monday is sent and noted"]
    shutil.copy(copy, path)
    turn.wait(timeout=60)
    assert listen.recv() == (
        f"LedgerError: {path} lacks the order 'monday', and this program has seen it there. An old "
        "copy of the ledger lacks the newest orders, and they would be sent again: note each of "
        "them in it with claim() and answer(), under the same key, before any program starts"
    )
    program.join(timeout=60)
    assert MadeUpBroker(book).received() == ["monday"]
