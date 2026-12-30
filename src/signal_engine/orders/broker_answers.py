"""Doubt what the broker says about the account until the numbers fit together.

Problem: a trading program compares what it holds with what it wants and orders the difference.
If the broker reports an empty account by mistake, the difference is everything, and the program
buys all of it a second time.

Lesson: the paper account of a broker once showed no shares, and an equity that was equal to the
cash. Both numbers were wrong and fitted each other perfectly. Only a note from the day before
gives such an answer away: the cash is still as low as after the purchase, and no sale explains
where the shares have gone.

Limits: for plain shares, without futures or options. The cost of the shares has to be counted
as the broker counts it, or an honest answer after a sale is refused. Money that is paid in or
out looks like a wrong answer; then look at the account yourself and note the new balance. A
holding that is missing and small stays inside the tolerance, and dividends and fees have to.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Holding:
    """One position as the broker reports it, with the price now and the price paid."""

    symbol: str
    quantity: Decimal
    price: Decimal
    paid: Decimal


@dataclass(frozen=True)
class AccountAnswer:
    """One answer of the broker. ``last_close`` is its own figure for the equity at that time."""

    equity: Decimal
    cash: Decimal
    last_close: Decimal | None
    holdings: tuple[Holding, ...]

    @property
    def worth(self) -> Decimal:
        """What all holdings are worth at the prices of now."""
        return sum((one.quantity * one.price for one in self.holdings), Decimal(0))

    @property
    def balance(self) -> Decimal:
        """The cash plus what the holdings cost. It moves with sales and not with prices."""
        return self.cash + sum((one.quantity * one.paid for one in self.holdings), Decimal(0))


@dataclass(frozen=True)
class Tolerance:
    """How far two numbers may be apart.

    ``sums``: the equity and the cash plus holdings, as a part of the equity. ``one_day``: the
    equity and the last close, as a part of the last close. ``balance``: the balance and the
    noted one, as a part of the noted one.
    """

    sums: Decimal = Decimal("0.05")
    one_day: Decimal = Decimal("0.20")
    balance: Decimal = Decimal("0.01")


class AnswerInDoubtError(Exception):
    """The numbers of the broker do not fit together. Nothing may be ordered or noted from them."""

    def __init__(self, doubts: list[str]) -> None:
        super().__init__("; ".join(doubts))
        self.doubts = tuple(doubts)


def check_answer(
    answer: AccountAnswer,
    *,
    noted_balance: Decimal | None,
    cost_of_sold: Decimal = Decimal(0),
    proceeds: Decimal = Decimal(0),
    tolerance: Tolerance | None = None,
) -> Decimal:
    """Return the balance to note for the next check, or raise AnswerInDoubtError.

    ``noted_balance`` is what the last check returned. None means that there is no note yet, and
    then the most important comparison is missing: look at the account yourself on that day.

    ``cost_of_sold`` and ``proceeds`` are about the shares that were sold since that note, from
    your own records: what they had cost (their number times ``Holding.paid``), and the money
    that the sale has brought.
    """
    if not all(number.is_finite() and number >= 0 for number in (cost_of_sold, proceeds)):
        raise ValueError("cost_of_sold and proceeds must be numbers from 0 up")
    if noted_balance is not None and not noted_balance.is_finite():
        raise ValueError("noted_balance must be a number")
    allowed = tolerance or Tolerance()
    last_close = answer.last_close or Decimal(0)
    numbers = (answer.equity, answer.cash, answer.worth, answer.balance, last_close)
    if not all(number.is_finite() for number in numbers) or answer.equity <= 0:
        raise AnswerInDoubtError(["the equity, the cash or a holding is not a usable number"])

    doubts = []
    apart = (answer.equity - answer.cash - answer.worth) / answer.equity
    if abs(apart) > allowed.sums:
        doubts.append(
            f"the equity and the cash plus {len(answer.holdings)} holdings are {apart:.0%} apart"
        )
    if answer.last_close is not None:
        move = answer.equity - answer.last_close
        if abs(move) > allowed.one_day * answer.last_close:
            doubts.append("the equity is too far away from the last close to be a move of one day")
    if noted_balance is not None:
        expected = noted_balance - cost_of_sold + proceeds
        if abs(answer.balance - expected) > allowed.balance * noted_balance:
            doubts.append("the balance moved since the last note and no sale explains it")
    if doubts:
        raise AnswerInDoubtError(doubts)
    return answer.balance
