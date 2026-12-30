"""Is an honest answer accepted, and is each kind of wrong answer refused?"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from functools import partial

import pytest
from hypothesis import given
from hypothesis import strategies as st

from signal_engine.orders import (
    AccountAnswer,
    AnswerInDoubtError,
    Holding,
    Tolerance,
    check_answer,
)

ABC = Holding("ABC", quantity=Decimal(100), price=Decimal(500), paid=Decimal(450))
XYZ = Holding("XYZ", quantity=Decimal(400), price=Decimal(100), paid=Decimal(110))
HONEST = AccountAnswer(
    equity=Decimal(100_000), cash=Decimal(10_000), last_close=Decimal(99_000), holdings=(ABC, XYZ)
)
NOTED = Decimal(99_000)


def test_an_honest_answer_returns_the_balance_to_note() -> None:
    assert check_answer(HONEST, noted_balance=None) == NOTED
    assert check_answer(HONEST, noted_balance=NOTED) == NOTED


def test_prices_do_not_move_the_balance() -> None:
    fallen = replace(
        HONEST, equity=Decimal(90_000), holdings=(replace(ABC, price=Decimal(400)), XYZ)
    )
    assert fallen.balance == HONEST.balance


@pytest.mark.parametrize("holdings", [(), (ABC,)], ids=["empty", "cut off"])
def test_a_list_that_shows_too_little_is_refused(holdings: tuple[Holding, ...]) -> None:
    with pytest.raises(AnswerInDoubtError, match="apart"):
        check_answer(replace(HONEST, holdings=holdings), noted_balance=None)


def test_hidden_shares_are_noticed_although_all_numbers_agree() -> None:
    """The answer that taught the lesson: no shares, and an equity that is only the cash."""
    hidden = AccountAnswer(
        equity=Decimal(10_000), cash=Decimal(10_000), last_close=Decimal(10_000), holdings=()
    )
    assert check_answer(hidden, noted_balance=None) == 10_000, "without a note it looks fine"
    with pytest.raises(AnswerInDoubtError, match="no sale explains it"):
        check_answer(hidden, noted_balance=NOTED)


@pytest.mark.parametrize("last_close", [Decimal(83_000), Decimal(126_000)], ids=["rise", "fall"])
def test_a_move_that_is_too_big_for_one_day_is_refused(last_close: Decimal) -> None:
    with pytest.raises(AnswerInDoubtError, match="move of one day"):
        check_answer(replace(HONEST, last_close=last_close), noted_balance=None)


def test_a_new_account_has_no_last_close() -> None:
    assert check_answer(replace(HONEST, last_close=None), noted_balance=None) == NOTED


XYZ_COST = XYZ.quantity * XYZ.paid


@pytest.mark.parametrize(
    "sold_for",
    [Decimal(8_000), Decimal(38_000), Decimal(60_000)],
    ids=["big loss", "loss", "profit"],
)
def test_a_sale_explains_a_new_balance(sold_for: Decimal) -> None:
    after = replace(
        HONEST, equity=60_000 + sold_for, cash=10_000 + sold_for, last_close=None, holdings=(ABC,)
    )
    with pytest.raises(AnswerInDoubtError, match="no sale explains it"):
        check_answer(after, noted_balance=NOTED)
    noted = check_answer(after, noted_balance=NOTED, cost_of_sold=XYZ_COST, proceeds=sold_for)
    assert noted == after.balance


def test_a_sale_does_not_hide_that_other_shares_are_missing() -> None:
    """XYZ was sold for exactly what it had cost. ABC, almost half of the account, is not shown."""
    cash = 10_000 + XYZ_COST
    hidden = AccountAnswer(equity=cash, cash=cash, last_close=cash, holdings=())
    with pytest.raises(AnswerInDoubtError, match="no sale explains it"):
        check_answer(hidden, noted_balance=NOTED, cost_of_sold=XYZ_COST, proceeds=XYZ_COST)


@pytest.mark.parametrize("wrong", [Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def test_your_own_records_have_to_be_usable_as_well(wrong: Decimal) -> None:
    with pytest.raises(ValueError, match="cost_of_sold and proceeds"):
        check_answer(HONEST, noted_balance=NOTED, cost_of_sold=wrong)
    with pytest.raises(ValueError, match="cost_of_sold and proceeds"):
        check_answer(HONEST, noted_balance=NOTED, proceeds=wrong)


def test_a_note_that_is_no_number_is_refused() -> None:
    with pytest.raises(ValueError, match="noted_balance"):
        check_answer(HONEST, noted_balance=Decimal("NaN"))


def test_every_doubt_is_named() -> None:
    with pytest.raises(AnswerInDoubtError) as caught:
        check_answer(replace(HONEST, last_close=Decimal(50_000), holdings=()), noted_balance=NOTED)
    assert len(caught.value.doubts) == 3
    assert str(caught.value) == "; ".join(caught.value.doubts)


def only_cash(
    equity: int, *, cash: int | None = None, last_close: int | None = None
) -> AccountAnswer:
    return AccountAnswer(
        equity=Decimal(equity),
        cash=Decimal(equity if cash is None else cash),
        last_close=None if last_close is None else Decimal(last_close),
        holdings=(),
    )


@pytest.mark.parametrize(
    ("answer", "noted", "accepted"),
    [
        (only_cash(1000, cash=950), None, True),
        (only_cash(1000, cash=949), None, False),
        (only_cash(1000, cash=1050), None, True),
        (only_cash(1000, cash=1051), None, False),
        (only_cash(1200, last_close=1000), None, True),
        (only_cash(1201, last_close=1000), None, False),
        (only_cash(800, last_close=1000), None, True),
        (only_cash(799, last_close=1000), None, False),
        (only_cash(990), 1000, True),
        (only_cash(989), 1000, False),
        (only_cash(1010), 1000, True),
        (only_cash(1011), 1000, False),
    ],
)
def test_a_number_on_the_limit_passes_and_one_beyond_it_does_not(
    answer: AccountAnswer, noted: int | None, accepted: bool
) -> None:
    noted_balance = None if noted is None else Decimal(noted)
    if accepted:
        check_answer(answer, noted_balance=noted_balance)
    else:
        with pytest.raises(AnswerInDoubtError):
            check_answer(answer, noted_balance=noted_balance)


@pytest.mark.parametrize(
    ("balance", "accepted"), [(939, False), (940, True), (950, True), (960, True), (961, False)]
)
def test_a_sale_moves_the_limits_and_does_not_widen_them(balance: int, accepted: bool) -> None:
    """Shares that had cost 150 were sold for 100. So 1000 becomes 950, within ten."""
    check = partial(
        check_answer,
        noted_balance=Decimal(1000),
        cost_of_sold=Decimal(150),
        proceeds=Decimal(100),
    )
    if accepted:
        check(only_cash(balance))
    else:
        with pytest.raises(AnswerInDoubtError):
            check(only_cash(balance))


def test_the_tolerance_can_be_chosen() -> None:
    rough = Tolerance(sums=Decimal("0.5"))
    assert check_answer(replace(HONEST, holdings=(ABC,)), noted_balance=None, tolerance=rough)


@pytest.mark.parametrize(
    "answer",
    [
        replace(HONEST, equity=Decimal(0)),
        replace(HONEST, equity=Decimal(-1)),
        replace(HONEST, equity=Decimal("NaN")),
        replace(HONEST, cash=Decimal("Infinity")),
        replace(HONEST, last_close=Decimal("NaN")),
        replace(HONEST, holdings=(replace(ABC, price=Decimal("NaN")), XYZ)),
        replace(HONEST, holdings=(replace(ABC, paid=Decimal("NaN")), XYZ)),
    ],
    ids=["zero", "below zero", "no equity", "endless cash", "no last close", "no price", "no cost"],
)
def test_numbers_that_cannot_be_used_are_refused(answer: AccountAnswer) -> None:
    with pytest.raises(AnswerInDoubtError, match="not a usable number"):
        check_answer(answer, noted_balance=NOTED)


money = st.decimals(min_value=1, max_value=1_000, places=2)
holding = st.builds(Holding, st.just("ABC"), quantity=money, price=money, paid=money)


@given(cash=money, holdings=st.lists(holding, min_size=1, max_size=5))
def test_shares_that_vanish_are_noticed_unless_they_are_small(
    cash: Decimal, holdings: list[Holding]
) -> None:
    worth = sum((one.quantity * one.price for one in holdings), Decimal(0))
    full = AccountAnswer(cash + worth, cash, None, tuple(holdings))
    noted = check_answer(full, noted_balance=None)
    assert check_answer(full, noted_balance=noted) == noted

    lost = holdings[0]
    hidden = AccountAnswer(full.equity - lost.quantity * lost.price, cash, None, full.holdings[1:])
    if lost.quantity * lost.paid > noted / 100:
        with pytest.raises(AnswerInDoubtError):
            check_answer(hidden, noted_balance=noted)
    else:
        check_answer(hidden, noted_balance=noted)


@given(cash=money, holdings=st.lists(holding, min_size=2, max_size=5), sold_at=money)
def test_a_sale_at_any_price_never_hides_missing_shares(
    cash: Decimal, holdings: list[Holding], sold_at: Decimal
) -> None:
    def shows(*shown: Holding) -> AccountAnswer:
        cash_now = cash + proceeds
        worth = sum((one.quantity * one.price for one in shown), Decimal(0))
        return AccountAnswer(cash_now + worth, cash_now, None, shown)

    sold, lost, *others = holdings
    cost, proceeds = sold.quantity * sold.paid, sold.quantity * sold_at
    noted = cash + sum((one.quantity * one.paid for one in holdings), Decimal(0))
    honest = shows(lost, *others)
    check_answer(honest, noted_balance=noted, cost_of_sold=cost, proceeds=proceeds)
    if lost.quantity * lost.paid > noted / 100:
        with pytest.raises(AnswerInDoubtError, match="no sale explains it"):
            check_answer(shows(*others), noted_balance=noted, cost_of_sold=cost, proceeds=proceeds)
