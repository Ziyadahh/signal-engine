"""Is only the account accepted that was meant?"""

from __future__ import annotations

import pydoc

import pytest

from signal_engine.orders import WrongAccountError, expected_account, require_account


def test_the_right_account_is_accepted() -> None:
    expected = expected_account("TRADING_ACCOUNT", {"TRADING_ACCOUNT": " EXAMPLE-ONE \n"})
    require_account("EXAMPLE-ONE", expected)


@pytest.mark.parametrize("environment", [{}, {"TRADING_ACCOUNT": "  "}], ids=["missing", "empty"])
def test_an_account_that_is_not_set_is_an_error(environment: dict[str, str]) -> None:
    with pytest.raises(WrongAccountError, match="set TRADING_ACCOUNT"):
        expected_account("TRADING_ACCOUNT", environment)


@pytest.mark.parametrize("reported", [None, "", "  ", 81, ["EXAMPLE-ONE"]])
def test_an_answer_without_an_account_is_refused(reported: object) -> None:
    with pytest.raises(WrongAccountError, match="did not say"):
        require_account(reported, "EXAMPLE-ONE")


@pytest.mark.parametrize("reported", ["EXAMPLE-TWO", "example-one", "EXAMPLE-ONE-2", "EXAMPLE"])
def test_another_account_is_refused_without_naming_it(reported: str) -> None:
    with pytest.raises(WrongAccountError, match="another account") as caught:
        require_account(reported, "EXAMPLE-ONE")
    assert "EXAMPLE" not in str(caught.value)


def test_the_real_environment_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADING_ACCOUNT", "EXAMPLE-ONE")
    assert expected_account("TRADING_ACCOUNT") == "EXAMPLE-ONE"


def test_the_help_text_does_not_show_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """It once did: help() prints default values, and the environment was one, with all keys."""
    monkeypatch.setenv("BROKER_KEY", "made-up-value-123")
    # Only yes or no is compared, so that a failing test does not print the keys either.
    shown = "made-up-value-123" in pydoc.render_doc(expected_account)
    assert not shown
