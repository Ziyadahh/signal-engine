"""Does an order leave at most once, and is a doubtful end never called "not sent"?"""

from __future__ import annotations

import errno
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

import pytest

from signal_engine import _durable
from signal_engine.orders import (
    AlreadyClaimedError,
    AskTheBrokerError,
    ClaimLedger,
    LedgerError,
    Order,
    OrderRefusedError,
    Outcome,
    Receipt,
    Side,
    send_once,
)
from signal_engine.safety import EmergencyStop, TradingStoppedError
from tests.orders.made_up_broker import MadeUpBroker

ORDER = Order(key="monday buy ABC", symbol="ABC", side=Side.BUY, quantity=Decimal(10))


@pytest.fixture
def ledger(tmp_path: Path) -> ClaimLedger:
    return ClaimLedger.create(tmp_path / "orders.jsonl")


@pytest.fixture
def broker(tmp_path: Path) -> MadeUpBroker:
    return MadeUpBroker(tmp_path / "book")


def outcome_of(ledger: ClaimLedger) -> Outcome | None:
    return ledger.claims()[ORDER.key].outcome


def ends_with(error: BaseException) -> Callable[[Order], NoReturn]:
    def send(_: Order) -> NoReturn:
        raise error

    return send


def no_room_for_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the disk be full when the ledger wants to write its second line."""
    real, lines = _durable.write_all, 0

    def write(descriptor: int, text: str) -> None:
        nonlocal lines
        lines += 1
        if lines == 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(descriptor, text)

    monkeypatch.setattr(_durable, "write_all", write)


def test_an_order_is_sent_and_noted(ledger: ClaimLedger, broker: MadeUpBroker) -> None:
    receipt = send_once(ledger, ORDER, broker.send)
    claim = ledger.claims()[ORDER.key]
    assert receipt.broker_id == "81"
    assert claim.outcome is Outcome.SENT
    assert claim.evidence == "the broker calls it 81"
    assert claim.order == {"symbol": "ABC", "side": "buy", "quantity": "10"}


def test_the_claim_is_stored_before_the_order_leaves(
    ledger: ClaimLedger, broker: MadeUpBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps: list[str] = []
    monkeypatch.setattr(_durable, "flush", lambda _: steps.append("stored"))

    def send(order: Order) -> Receipt:
        assert ledger.claims()[order.key].outcome is None
        steps.append("sent")
        return broker.send(order)

    send_once(ledger, ORDER, send)
    assert steps == ["stored", "sent", "stored"]


def test_a_second_run_does_not_send_again(ledger: ClaimLedger, broker: MadeUpBroker) -> None:
    send_once(ledger, ORDER, broker.send)
    with pytest.raises(AlreadyClaimedError):
        send_once(ledger, replace(ORDER, quantity=Decimal(11)), broker.send)
    assert broker.received() == [ORDER.key]


def test_inside_of_a_block_of_sending_nothing_is_sent(
    ledger: ClaimLedger, broker: MadeUpBroker
) -> None:
    """The block could catch the error of a send that goes on, and note "not sent" at once."""
    with ledger.sending(), pytest.raises(RuntimeError, match="call send_once without a block"):
        send_once(ledger, ORDER, broker.send)
    assert ledger.claims() == {}
    send_once(ledger, ORDER, broker.send)
    assert broker.received() == [ORDER.key]


def test_the_last_question_comes_after_the_claim_and_before_the_order_leaves(
    ledger: ClaimLedger, broker: MadeUpBroker
) -> None:
    def may_send() -> None:
        assert outcome_of(ledger) is None
        assert broker.received() == []

    send_once(ledger, ORDER, broker.send, may_send=may_send)
    assert broker.received() == [ORDER.key]


def test_an_order_that_is_held_back_leaves_no_open_question(
    tmp_path: Path, ledger: ClaimLedger, broker: MadeUpBroker
) -> None:
    (tmp_path / "stops").mkdir()
    stop = EmergencyStop(tmp_path / "stops", {"trend"})
    stop.stop("the prices look wrong", by="the morning check")
    with pytest.raises(TradingStoppedError, match="the prices look wrong"):
        send_once(ledger, ORDER, broker.send, may_send=lambda: stop.require_running("trend"))
    claim = ledger.claims()[ORDER.key]
    assert claim.outcome is Outcome.NOT_SENT
    assert "TradingStoppedError" in claim.evidence
    assert "the prices look wrong" in claim.evidence
    assert broker.received() == []


@pytest.mark.parametrize("answer", [True, False])
def test_the_last_question_may_not_be_answered_with_yes_or_no(
    ledger: ClaimLedger, broker: MadeUpBroker, answer: bool
) -> None:
    """A check that returns False looks right, and the order would leave all the same."""
    with pytest.raises(TypeError, match=f"may_send returned {answer}"):
        send_once(ledger, ORDER, broker.send, may_send=lambda: answer)  # type: ignore[arg-type]
    assert broker.received() == []
    assert outcome_of(ledger) is Outcome.NOT_SENT


@pytest.mark.parametrize("error", [TimeoutError(), ConnectionResetError(), ValueError("bad JSON")])
def test_an_unclear_end_leaves_the_claim_open(
    ledger: ClaimLedger, broker: MadeUpBroker, error: Exception
) -> None:
    with pytest.raises(AskTheBrokerError, match=type(error).__name__) as caught:
        send_once(ledger, ORDER, ends_with(error))
    assert caught.value.__cause__ is error
    assert outcome_of(ledger) is None
    with pytest.raises(AskTheBrokerError):
        send_once(ledger, ORDER, broker.send)
    assert broker.received() == []


def test_the_text_says_that_a_no_of_the_broker_can_come_too_early(ledger: ClaimLedger) -> None:
    """The reply is lost, and the order arrives a moment after somebody has asked for it.

    An earlier text did not say so. Who noted the first "no" and tried again bought twice.
    """
    with pytest.raises(AskTheBrokerError) as caught:
        send_once(ledger, ORDER, ends_with(TimeoutError()))
    assert str(caught.value) == (
        f"Sending ended with TimeoutError. Ask the broker whether it has the order "
        f"{caught.value.claim}. If it says no, ask again a little later, because the order can "
        "still be on its way. Then note the answer in the ledger. Do not send it again."
    )


def test_a_person_who_stops_the_program_leaves_the_claim_open(ledger: ClaimLedger) -> None:
    with pytest.raises(KeyboardInterrupt):
        send_once(ledger, ORDER, ends_with(KeyboardInterrupt()))
    assert outcome_of(ledger) is None


def test_an_answer_that_is_no_receipt_leaves_the_claim_open(ledger: ClaimLedger) -> None:
    with pytest.raises(AskTheBrokerError, match="AttributeError"):
        send_once(ledger, ORDER, lambda _: None)  # type: ignore[arg-type, return-value]
    assert outcome_of(ledger) is None


def test_an_answer_without_an_id_leaves_the_claim_open(ledger: ClaimLedger) -> None:
    with pytest.raises(AskTheBrokerError, match="Sending ended with ValueError"):
        send_once(ledger, ORDER, lambda order: Receipt(order=order, broker_id=""))
    assert outcome_of(ledger) is None


def test_an_answer_that_cannot_be_noted_says_what_the_broker_calls_the_order(
    ledger: ClaimLedger, broker: MadeUpBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_room_for_the_answer(monkeypatch)
    with pytest.raises(AskTheBrokerError, match=r"calls it 81, .*No space left") as caught:
        send_once(ledger, ORDER, broker.send)
    assert caught.value.receipt == Receipt(order=ORDER, broker_id="81")
    assert broker.received() == [ORDER.key]
    assert outcome_of(ledger) is None


def test_a_ledger_that_is_busy_after_the_send_does_not_hide_that_the_order_left(
    tmp_path: Path, broker: MadeUpBroker
) -> None:
    path = tmp_path / "orders.jsonl"
    ClaimLedger.create(path)
    with path.open("rb") as other:

        def send(order: Order) -> Receipt:
            _durable.lock(other.fileno(), wait_seconds=0)
            return broker.send(order)

        with pytest.raises(AskTheBrokerError, match="calls it 81"):
            send_once(ClaimLedger(path, wait_seconds=0.05), ORDER, send)


@pytest.fixture
def link(tmp_path: Path) -> Path:
    """Return a symbolic link to a new ledger."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "ledger")
    ClaimLedger.create(link)
    return link


def test_a_link_that_leads_to_itself_does_not_hide_that_the_order_left(
    link: Path, broker: MadeUpBroker
) -> None:
    """Up to Python 3.12 this was a RuntimeError, and that one means that nothing was sent."""

    def send(order: Order) -> Receipt:
        link.unlink()
        link.symlink_to(link.name)
        return broker.send(order)

    with pytest.raises(AskTheBrokerError, match=r"calls it 81, .*cannot be looked at") as caught:
        send_once(ClaimLedger(link), ORDER, send)
    assert caught.value.receipt == Receipt(order=ORDER, broker_id="81")


def test_a_link_that_changes_while_the_claim_is_stored_sends_nothing(
    tmp_path: Path, link: Path, broker: MadeUpBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every other program reads another file by now, and finds no claim there."""
    ledger = ClaimLedger(link)

    def flush(_: int) -> None:
        monkeypatch.undo()
        link.unlink()
        link.symlink_to(tmp_path / "another ledger")

    monkeypatch.setattr(_durable, "flush", flush)
    with pytest.raises(LedgerError, match=r"leads to .*another ledger, but when"):
        send_once(ledger, ORDER, broker.send)
    assert broker.received() == []


def test_a_clear_no_is_noted_and_the_next_order_may_leave(
    ledger: ClaimLedger, broker: MadeUpBroker
) -> None:
    with pytest.raises(OrderRefusedError):
        send_once(ledger, ORDER, ends_with(OrderRefusedError("not enough cash")))
    claim = ledger.claims()[ORDER.key]
    assert claim.outcome is Outcome.NOT_SENT
    assert claim.evidence == "the broker refused it: not enough cash"
    with pytest.raises(AlreadyClaimedError):
        send_once(ledger, ORDER, broker.send)
    send_once(ledger, replace(ORDER, key="monday buy ABC, second try"), broker.send)
    assert broker.received() == ["monday buy ABC, second try"]


def test_a_refusal_that_cannot_be_noted_is_still_a_refusal(
    ledger: ClaimLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_room_for_the_answer(monkeypatch)
    with pytest.raises(OrderRefusedError, match="not enough cash") as caught:
        send_once(ledger, ORDER, ends_with(OrderRefusedError("not enough cash")))
    (note,) = caught.value.__notes__
    assert "the claim stays open" in note
    assert "No space left on device" in note
    assert outcome_of(ledger) is None


@pytest.mark.parametrize(
    "wrong",
    [
        replace(ORDER, key="monday buy XYZ"),
        replace(ORDER, symbol="XYZ"),
        replace(ORDER, side=Side.SELL),
        replace(ORDER, quantity=Decimal(100)),
    ],
    ids=["key", "symbol", "side", "quantity"],
)
def test_a_receipt_for_another_order_leaves_the_claim_open(
    ledger: ClaimLedger, wrong: Order
) -> None:
    receipt = Receipt(order=wrong, broker_id="81")
    with pytest.raises(AskTheBrokerError, match="receipt is for another order") as caught:
        send_once(ledger, ORDER, lambda _: receipt)
    assert caught.value.receipt is receipt
    assert outcome_of(ledger) is None


def test_ten_and_ten_point_zero_are_the_same_quantity(ledger: ClaimLedger) -> None:
    echo = replace(ORDER, quantity=Decimal("10.0"))
    send_once(ledger, ORDER, lambda _: Receipt(order=echo, broker_id="81"))
    assert outcome_of(ledger) is Outcome.SENT


def test_without_a_ledger_nothing_is_sent(tmp_path: Path, broker: MadeUpBroker) -> None:
    with pytest.raises(LedgerError, match="missing"):
        send_once(ClaimLedger(tmp_path / "lost.jsonl"), ORDER, broker.send)
    assert broker.received() == []


def test_a_claim_that_cannot_be_stored_sends_nothing(
    ledger: ClaimLedger, broker: MadeUpBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_full(*_: object) -> NoReturn:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(_durable, "write_all", disk_full)
    with pytest.raises(LedgerError, match="No space left"):
        send_once(ledger, ORDER, broker.send)
    assert broker.received() == []
