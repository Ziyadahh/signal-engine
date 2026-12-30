"""A program is killed in the middle of an order. What happens when it starts again?

Run it: python examples/crash_between_claim_and_send.py
"""

from __future__ import annotations

import multiprocessing
import os
import signal
import tempfile
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from textwrap import fill, indent

from signal_engine.orders import (
    AskTheBrokerError,
    ClaimLedger,
    Order,
    Outcome,
    Receipt,
    Side,
    send_once,
)

SPAWN = multiprocessing.get_context("spawn")
ORDER = Order(key="monday, buy ABC", symbol="ABC", side=Side.BUY, quantity=Decimal(10))


class Broker:
    """Takes every order, even the same one twice. A file holds the orders that have arrived."""

    def __init__(self, book: Path) -> None:
        self.book = book
        self.book.touch()

    def place(self, request: dict[str, str]) -> dict[str, str]:
        """Take an order, and answer with what has arrived."""
        with self.book.open("a") as book:
            book.write(request["your_id"] + "\n")
        return {**request, "our_id": "1"}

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

    def count(self) -> int:
        """Return how many orders have arrived."""
        return len(self.book.read_text().splitlines())


def die() -> None:
    """End this process at once, as a power cut would."""
    os.kill(os.getpid(), signal.SIGKILL)


def careful_program(broker: Broker, ledger: ClaimLedger, dies_before_sending: bool) -> None:
    """Claim the order, and die just before or just after it leaves."""

    def send_and_die(order: Order) -> Receipt:
        if dies_before_sending:
            die()
        receipt = broker.send(order)
        die()
        return receipt

    send_once(ledger, ORDER, send_and_die)


def careless_program(broker: Broker) -> None:
    """Send the order without a claim, and die just after it has left."""
    broker.send(ORDER)
    die()


def run_until_it_dies(program: Callable[..., None], *arguments: object) -> None:
    """Run a program in a process of its own and wait for its end."""
    process = SPAWN.Process(target=program, args=arguments)
    process.start()
    process.join()
    if process.exitcode != -signal.SIGKILL:
        raise SystemExit("the program was not killed as planned")


def kill_and_start_again(folder: Path, dies_before_sending: bool) -> None:
    """Kill the careful program, start it once more, and do what it asks for."""
    folder.mkdir()
    broker, ledger = Broker(folder / "broker"), ClaimLedger.create(folder / "ledger")
    run_until_it_dies(careful_program, broker, ledger, dies_before_sending)
    try:
        send_once(ledger, ORDER, broker.send)
    except AskTheBrokerError as error:
        print("   The second start sends nothing and says:")
        print(indent(fill(str(error), 85, break_on_hyphens=False), "     "))
    else:
        raise SystemExit("the order was sent again")
    arrived = broker.count()
    outcome = Outcome.SENT if arrived else Outcome.NOT_SENT
    ledger.answer(ORDER.key, outcome, "looked into the order book of the broker")
    print(f"   Orders that the broker has: {arrived}. The ledger notes: {outcome}.\n")


def main() -> None:
    """Tell the story."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        print("A program claims an order in the ledger, and then it is killed.\n")
        print("1. Killed just before the order left")
        kill_and_start_again(folder / "before", dies_before_sending=True)
        print("2. Killed just after the order left")
        kill_and_start_again(folder / "after", dies_before_sending=False)
        print("The ledger looks the same in both cases. Only the broker can tell them apart.\n")

        print("3. For comparison: a program without a ledger, killed and started again")
        broker = Broker(folder / "careless")
        run_until_it_dies(careless_program, broker)
        run_until_it_dies(careless_program, broker)
        print(f"   Orders that the broker has: {broker.count()}, for one decision.")


if __name__ == "__main__":
    main()
