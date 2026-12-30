"""One day of a small trading program, step by step, and five more runs that order nothing.

Run it: python examples/a_trading_day.py

What to do after a program has died in the middle of an order is in the example
crash_between_claim_and_send.py.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

from signal_engine.market import ExchangeCalendar
from signal_engine.orders import (
    AccountAnswer,
    AlreadyClaimedError,
    AnswerInDoubtError,
    ClaimLedger,
    Holding,
    Order,
    Receipt,
    Side,
    WrongAccountError,
    check_answer,
    expected_account,
    require_account,
    send_once,
)
from signal_engine.safety import EmergencyStop, TradingStoppedError

SETTINGS = {"TREND_ACCOUNT": "paper-one"}  # a real program takes them from os.environ
PRICE = Decimal(100)


class Broker:
    """A made-up broker. It answers with words in a dictionary, as a real one does on the web."""

    def __init__(self) -> None:
        self.cash, self.shares = Decimal(10_000), Decimal(0)
        self.orders: list[dict[str, str]] = []
        self.mistake: dict[str, str] = {}

    def account(self) -> dict[str, str]:
        """Describe the account. ``mistake`` holds what the broker gets wrong today."""
        truth = {
            "id": "paper-one",
            "cash": str(self.cash),
            "equity": str(self.cash + self.shares * PRICE),
            "last_close": "10000",
            "shares": str(self.shares),
            "price": str(PRICE),
            "paid": str(PRICE),
        }
        return {**truth, **self.mistake}

    def place(self, request: dict[str, str]) -> dict[str, str]:
        """Take an order, and answer with what has arrived."""
        self.orders.append(request)
        return {**request, "our_id": f"B-{len(self.orders)}"}

    def fill(self) -> None:
        """Turn the newest order into shares."""
        bought = Decimal(self.orders[-1]["quantity"])
        self.shares, self.cash = self.shares + bought, self.cash - bought * PRICE


def trading_day(
    today: date, wanted: Decimal, broker: Broker, folder: Path, meanwhile: Callable[[], None]
) -> None:
    """Ask each question in its order. An error means "no", and nothing is ordered after it.

    ``folder`` keeps what has to survive the night: the ledger, the stops and a note of the
    balance. ``meanwhile`` is only for the story: it happens after the claim, before the send.
    """
    ask("Is the exchange open?")
    closed = ExchangeCalendar().why_closed(today)
    if closed is not None:
        print(f"no: {closed}")
        return
    print("yes")

    ask("Is this the right account?")
    account = broker.account()
    require_account(account["id"], expected_account("TREND_ACCOUNT", SETTINGS))
    print("yes")

    ask("Do its numbers fit together?")
    abc = Holding(
        symbol="ABC",
        quantity=Decimal(account["shares"]),
        price=Decimal(account["price"]),
        paid=Decimal(account["paid"]),
    )
    answer = AccountAnswer(
        equity=Decimal(account["equity"]),
        cash=Decimal(account["cash"]),
        last_close=Decimal(account["last_close"]),
        holdings=(abc,),
    )
    note = folder / "balance"
    balance = check_answer(answer, noted_balance=Decimal(note.read_text()))
    note.write_text(str(balance))
    print("yes")

    ask("May the strategy trade?")
    stop = EmergencyStop(folder / "stops", strategies={"trend"})
    stop.require_running("trend")
    print("yes")

    def ask_again() -> None:
        meanwhile()
        stop.require_running("trend")

    missing = wanted - abc.quantity
    ask(f"May {missing} ABC be bought?")
    order = Order(f"{today} trend buy ABC", "ABC", Side.BUY, missing)
    ledger = ClaimLedger(folder / "orders.ledger")
    receipt = send_once(ledger, order, lambda order: send(broker, order), may_send=ask_again)
    print(f"yes: claimed, sent, and noted as {receipt.broker_id}")


def send(broker: Broker, order: Order) -> Receipt:
    """Place an order, and build the receipt from the answer, field by field."""
    request = {
        "your_id": order.key,
        "symbol": order.symbol,
        "side": order.side.value,
        "quantity": str(order.quantity),
    }
    reply = broker.place(request)
    received = Order(
        key=reply["your_id"],
        symbol=reply["symbol"],
        side=Side(reply["side"]),
        quantity=Decimal(reply["quantity"]),
    )
    return Receipt(order=received, broker_id=reply["our_id"])


def ask(question: str) -> None:
    """Print a question, and leave the rest of the line for the answer."""
    print(f"   {question:<30}", end="")


def main() -> None:
    """Tell the story of one week in April 2031."""
    with tempfile.TemporaryDirectory() as name:
        folder, broker = Path(name), Broker()

        # Done once, by a person who has looked at the account.
        ledger = ClaimLedger.create(folder / "orders.ledger")
        (folder / "stops").mkdir()
        (folder / "balance").write_text("10000")

        def run(
            day: int, title: str, wanted: int = 10, meanwhile: Callable[[], None] = lambda: None
        ) -> None:
            print(title)
            try:
                trading_day(date(2031, 4, day), Decimal(wanted), broker, folder, meanwhile)
            except (
                WrongAccountError,
                AnswerInDoubtError,
                TradingStoppedError,
                AlreadyClaimedError,
            ) as error:
                print(f"no: {error}")
            print()

        run(7, "Monday. The program holds nothing, and it wants 10 shares of ABC.")
        run(7, "Monday again. The order is not filled yet, so a second start wants 10 as well.")
        broker.fill()

        broker.mistake = {"id": "paper-two"}
        run(8, "Tuesday. The settings hold the key of another account.")

        broker.mistake = {"shares": "0", "equity": "9000"}
        run(9, "Wednesday. The broker forgets the shares, so the program would buy them again.")
        broker.mistake = {}

        run(
            10,
            "Thursday. It wants 20 now. After the claim a person types: touch stops/all.stop",
            wanted=20,
            meanwhile=(folder / "stops" / "all.stop").touch,
        )
        run(11, "Friday. A holiday.", wanted=20)

        print(f"The broker has {len(broker.orders)} order. The ledger has an answer to each claim:")
        for claim in ledger.claims().values():
            print(f"   {claim.key:<30}{claim.outcome}")


if __name__ == "__main__":
    main()
