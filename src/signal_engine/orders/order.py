"""An order, and what the broker says that it received.

Problem: an order is four plain values, and a wrong one costs money. The number 10 and the text
"10", or "buy" and "BUY", mean the same to a person and perhaps something else to a broker.

Lesson: the first version of the ledger took whatever it was given, wrote it down, and could not
read its own line again on the next day. So a value of the wrong type is refused here, before
anything is claimed or sent.

Limits: it knows no exchange and no broker. Whether the symbol exists, and whether half a share
can be bought, is for the caller to know.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class Side(StrEnum):
    """Buy or sell."""

    BUY = "buy"
    SELL = "sell"


_TYPES = {"key": str, "symbol": str, "side": Side, "quantity": Decimal}


@dataclass(frozen=True)
class Order:
    """One order.

    The key names the decision and not its numbers, for example "2031-03-14 trend buy ABC". A
    second run on the same day may find a slightly different quantity, and it has to run into
    the first claim all the same.
    """

    key: str
    symbol: str
    side: Side
    quantity: Decimal

    def __post_init__(self) -> None:
        """Refuse a value of another type, and a quantity that is not a number above 0."""
        for name, kind in _TYPES.items():
            _require_type(f"{name} of an order", getattr(self, name), kind)
        if not (self.quantity.is_finite() and self.quantity > 0):
            raise ValueError(f"the quantity of {self.key!r} must be a number above 0")


@dataclass(frozen=True)
class Receipt:
    """What the broker says that it received.

    Build ``order`` from the answer of the broker, field by field. If you pass your own order
    back, the comparison with it always succeeds.
    """

    order: Order
    broker_id: str

    def __post_init__(self) -> None:
        """Refuse an empty id. The ledger would keep it as evidence, and it proves nothing."""
        _require_type("broker_id of a receipt", self.broker_id, str)
        if not self.broker_id.strip():
            raise ValueError("a receipt needs the id of the order at the broker")


def _require_type(name: str, value: object, kind: type) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{name} must be a {kind.__name__} and not {value!r}")
