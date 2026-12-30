"""Trade on the account that was meant, or not at all.

Problem: several accounts at one broker differ only in the key. With a mixed-up key every
request is valid and every order is accepted, on the wrong account.

Lesson: the first guard was a list of symbols that belong to the other account and must not be
touched. Then one symbol was on both sides, and its position could not be sold any more. Symbols
cannot tell accounts apart, so now the id of the account is compared.

Limits: it compares the id and nothing else. It cannot know whether the id in the settings is the
right one.
"""

from __future__ import annotations

import os
from collections.abc import Mapping


class WrongAccountError(Exception):
    """The broker answers for another account, or does not say for which one."""


def expected_account(variable: str, environment: Mapping[str, str] | None = None) -> str:
    """Read the id of the account that is meant from an environment variable.

    Without ``environment`` it is the one of this process. It is not the default value itself,
    because a help text prints default values, and with them every key in the environment.
    """
    value = (os.environ if environment is None else environment).get(variable, "").strip()
    if not value:
        raise WrongAccountError(f"set {variable} to the id of the account that may be traded")
    return value


def require_account(reported: object, expected: str) -> None:
    """Raise WrongAccountError unless the broker reports exactly the expected id.

    ``reported`` comes from outside, so it can be anything. The ids are not in the error text,
    because error texts end up in logs and chat messages.
    """
    if not isinstance(reported, str) or not reported.strip():
        raise WrongAccountError("the broker did not say for which account it answers")
    if reported.strip() != expected:
        raise WrongAccountError("the broker answers for another account than the one that is meant")
