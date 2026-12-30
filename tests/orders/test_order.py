"""Is an order refused before it can be misunderstood?"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from signal_engine.orders import Order, Receipt, Side

ORDER = Order(key="monday buy ABC", symbol="ABC", side=Side.BUY, quantity=Decimal(10))


@pytest.mark.parametrize("quantity", ["0", "-1", "NaN", "Infinity"])
def test_a_quantity_must_be_a_number_above_zero(quantity: str) -> None:
    with pytest.raises(ValueError, match="above 0"):
        replace(ORDER, quantity=Decimal(quantity))


def test_a_part_of_a_share_can_be_ordered() -> None:
    assert replace(ORDER, quantity=Decimal("0.001")).quantity == Decimal("0.001")


@pytest.mark.parametrize(
    ("field", "value", "wanted"),
    [
        ("key", 7, "a str"),
        ("symbol", None, "a str"),
        ("side", "buy", "a Side"),
        ("quantity", 10, "a Decimal"),
        ("quantity", 0.1, "a Decimal"),
    ],
)
def test_a_value_of_another_type_is_named(field: str, value: Any, wanted: str) -> None:
    with pytest.raises(TypeError, match=f"{field} of an order must be {wanted} and not {value!r}"):
        replace(ORDER, **{field: value})


@pytest.mark.parametrize("broker_id", ["", " ", "\n"])
def test_a_receipt_needs_an_id(broker_id: str) -> None:
    """The ledger keeps the id as the evidence that the order arrived."""
    with pytest.raises(ValueError, match="needs the id of the order at the broker"):
        Receipt(order=ORDER, broker_id=broker_id)


@pytest.mark.parametrize("broker_id", [None, 81])
def test_an_id_of_another_type_is_named(broker_id: Any) -> None:
    with pytest.raises(TypeError, match=f"of a receipt must be a str and not {broker_id}"):
        Receipt(order=ORDER, broker_id=broker_id)
