"""Send one order at most once: claim it, ask if it may leave, send it, note the answer.

Problem: an order can fail in two ways that look the same from here. Either it never arrived, or
it arrived and only the reply was lost. Sending again is right in the first case and doubles the
order in the second.

Lesson: the first version asked "is this order noted?", noted it and sent it, as three steps.
Two programs could both hear "no", and when the note could not be written, the order left all
the same. Now asking and noting are one step under one lock, and without a stored note nothing
leaves. An error after that frees nothing: only a clear "no" from the broker counts as "not
sent".

Limits: nothing here tries again by itself, and nothing here asks the broker. That is the job of
a person, or of a program that knows how this broker searches for an order by its key. What
``send`` does inside cannot be seen from here. Some libraries try again by themselves after an
error, and then one claim stands for two orders: turn that off.
"""

from __future__ import annotations

from collections.abc import Callable

from signal_engine.orders.ledger import AskTheBrokerError, ClaimLedger, LedgerError, Outcome
from signal_engine.orders.order import Order, Receipt


class OrderRefusedError(Exception):
    """The broker said clearly that it did not take the order.

    Raise it only for such an answer. A lost connection or a timeout is not a refusal.
    """


def send_once(
    ledger: ClaimLedger,
    order: Order,
    send: Callable[[Order], Receipt],
    *,
    may_send: Callable[[], None] | None = None,
) -> Receipt:
    """Send the order if it was never claimed before, and return the receipt.

    ``send`` may try only once, also inside of the library that it uses. Give it a time limit of
    its own: the other programs have to wait until it is back. When it gives up, nothing that it
    started may go on. Only a child process made by ``fork`` is seen from here, and waited for. A
    thread, an older worker process or another program that is still sending is not, and "not
    sent" would be wrong a moment later.

    ``may_send`` is asked at the last moment, after the claim and right before the order leaves.
    It raises an error when the order has to stay, for example
    ``lambda: stop.require_running("trend")``. The order is then noted as not sent, and the error
    goes on to you. A new attempt after "not sent" is a new decision, and it needs a new key. An
    answer such as False would be easy to overlook, so any answer but None is an error as well.

    Raises AlreadyClaimedError, AskTheBrokerError or LedgerError when nothing was sent because of
    what the ledger says. Raises OrderRefusedError when the broker did not take the order. Raises
    AskTheBrokerError as well when the order left, or may have left, and that is not noted. Inside
    of a block of ``ledger.sending()`` it raises RuntimeError, and nothing is claimed or sent.
    """
    with ledger.sending():
        claim = ledger.claim(
            order.key,
            {"symbol": order.symbol, "side": order.side.value, "quantity": str(order.quantity)},
        )
        if may_send is not None:
            try:
                _ask(may_send)
            except Exception as error:
                _note_not_sent(ledger, order, error, f"held back, {type(error).__name__}: {error}")
                raise
        try:
            receipt = send(order)
            received, broker_id = receipt.order, receipt.broker_id
        except OrderRefusedError as refusal:
            _note_not_sent(ledger, order, refusal, f"the broker refused it: {refusal}")
            raise
        except Exception as error:
            raise AskTheBrokerError(claim, f"Sending ended with {type(error).__name__}") from error
        if received != order:
            reason = f"The receipt is for another order: {received}"
            raise AskTheBrokerError(claim, reason, receipt)
        try:
            ledger.answer(order.key, Outcome.SENT, f"the broker calls it {broker_id}")
        except LedgerError as error:
            reason = f"The broker calls it {broker_id}, but the ledger could not note that: {error}"
            raise AskTheBrokerError(claim, reason, receipt) from error
        return receipt


def _ask(may_send: Callable[[], object]) -> None:
    answer = may_send()
    if answer is not None:
        raise TypeError(
            f"may_send returned {answer!r}. It has to raise an error when the order must stay, and "
            "to return nothing when it may leave"
        )


def _note_not_sent(ledger: ClaimLedger, order: Order, error: Exception, evidence: str) -> None:
    """Note that the order did not leave. The error keeps its meaning when this fails."""
    try:
        ledger.answer(order.key, Outcome.NOT_SENT, evidence)
    except LedgerError as problem:
        error.add_note(f"The ledger could not note this, so the claim stays open: {problem}")
