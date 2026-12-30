"""A made-up broker that keeps its orders in a file, and programs that trade with it.

The programs run in processes of their own, so that a test can kill them.
"""

from __future__ import annotations

import itertools
import json
import time
from decimal import Decimal
from multiprocessing.connection import Connection
from multiprocessing.synchronize import Barrier
from pathlib import Path
from typing import Literal

from signal_engine.orders import (
    AlreadyClaimedError,
    AskTheBrokerError,
    ClaimLedger,
    LedgerError,
    Order,
    Receipt,
    Side,
    StillSendingError,
    send_once,
)

Moment = Literal["before the broker has it", "after the broker has it"]
Habit = Literal["opens the ledger once", "opens it again for each order"]


def order(key: str) -> Order:
    """Return an order to buy ten shares."""
    return Order(key=key, symbol="ABC", side=Side.BUY, quantity=Decimal(10))


class MadeUpBroker:
    """Accepts every order, even the same one twice, as some real brokers do."""

    def __init__(self, book: Path, *, delay: float = 0.0) -> None:
        self._book = book
        self._delay = delay

    def place(self, request: dict[str, str]) -> dict[str, str]:
        """Take an order, and answer with what has arrived. Each way takes some time."""
        time.sleep(self._delay)
        with self._book.open("a") as book:
            book.write(json.dumps(request) + "\n")
        time.sleep(self._delay)
        return {**request, "our_id": "81"}

    def send(self, order: Order) -> Receipt:
        """Place an order, and build the receipt from the answer, field by field."""
        request = {
            "your_id": order.key,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": str(order.quantity),
        }
        answer = self.place(request)
        received = Order(
            key=answer["your_id"],
            symbol=answer["symbol"],
            side=Side(answer["side"]),
            quantity=Decimal(answer["quantity"]),
        )
        return Receipt(order=received, broker_id=answer["our_id"])

    def received(self) -> list[str]:
        """Return the keys of all orders that arrived."""
        if not self._book.exists():
            return []
        return [json.loads(line)["your_id"] for line in self._book.read_text().splitlines()]


def send_and_hang(ledger: Path, book: Path, key: str, moment: Moment, tell: Connection) -> None:
    """Start to send an order, report it, and never finish."""
    broker = MadeUpBroker(book)

    def hangs(order: Order) -> Receipt:
        if moment == "after the broker has it":
            broker.send(order)
        tell.send("the order is on its way")
        time.sleep(600)
        raise AssertionError("the test should have killed this process")

    send_once(ClaimLedger(ledger), order(key), hangs)


def send_until_killed(ledger: Path, book: Path, tell: Connection) -> None:
    """Send one order after the other. Every start begins with the first order again."""
    broker = MadeUpBroker(book, delay=0.002)
    for number in itertools.count():
        try:
            send_once(ClaimLedger(ledger), order(f"order {number}"), broker.send)
        except AlreadyClaimedError:
            continue
        tell.send("one more order is done")


def ask_for_the_open_claim(ledger: ClaimLedger, tell: Connection) -> None:
    """Ask with a copy of the ledger object, and report the answer or the refusal."""
    try:
        tell.send(f"the open claim is {ledger.open_claim()}")
    except StillSendingError as error:
        tell.send(str(error))


def race(ledger: Path, book: Path, keys: list[str], start: Barrier, tell: Connection) -> None:
    """Try to send each order at the same moment as the other process."""
    broker = MadeUpBroker(book)
    sent = []
    for key in keys:
        start.wait(timeout=60)
        try:
            send_once(ClaimLedger(ledger), order(key), broker.send)
        except AlreadyClaimedError:
            continue
        sent.append(key)
    tell.send(sent)


def take_turns(
    ledger: Path, habit: Habit, book: Path, keys: list[str], turn: Barrier, tell: Connection
) -> None:
    """Try one order after the other, like a program that runs all day, and report each step.

    It waits for its turn before each order, and once more while the order is on its way.
    """
    broker, kept = MadeUpBroker(book), ClaimLedger(ledger)

    def send(order: Order) -> Receipt:
        receipt = broker.send(order)
        tell.send(f"{order.key} is on its way")
        turn.wait(timeout=60)
        return receipt

    for key in keys:
        turn.wait(timeout=60)
        opened = kept if habit == "opens the ledger once" else ClaimLedger(ledger)
        try:
            send_once(opened, order(key), send)
            tell.send(f"{key} is sent and noted")
        except (AlreadyClaimedError, AskTheBrokerError, LedgerError) as error:
            tell.send(f"{type(error).__name__}: {error}")
