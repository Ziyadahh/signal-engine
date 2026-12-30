"""Real processes: some are killed in the middle of an order, two race for the same order."""

from __future__ import annotations

import multiprocessing
import signal
import time
from collections import Counter
from collections.abc import Callable
from multiprocessing.connection import Connection
from multiprocessing.context import SpawnProcess
from pathlib import Path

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
    MadeUpBroker,
    Moment,
    ask_for_the_open_claim,
    order,
    race,
    send_and_hang,
    send_until_killed,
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
