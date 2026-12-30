"""Keep passwords and keys out of the logs.

Problem: a key gets into a log although no line of the program writes it there. A data provider
takes the key as a part of the web address, a request fails, and the error text contains the
whole address.

Lesson: the first repair cleaned the message and forgot the traceback. A log handler adds the
traceback later, when it turns the record into text, and it ends with the same error text. So
the cleaning has to come last: here it wraps the formatter and sees exactly what will be
written.

Limits: a secret is found when its exact text was registered, or when a name like ``api_key`` or
``password`` stands in front of it, with a colon or an equals sign between them. Without quotes
such a value ends at the first space or ``&``, and in quotes at the latest with its line, so a key
that fills several lines has to be registered. A secret that was changed (cut, reversed, written
in base64) passes. When in doubt too much is hidden, not too little.

Only the handlers that a logger has at that moment are covered. Not covered are a handler that
is added later, a logger below it with handlers of its own, a handler that sends the raw record,
``print``, and the traceback of a program that ends with an error. And when a handler cannot
write, logging itself prints the raw arguments, unless ``logging.raiseExceptions`` is False.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable
from urllib.parse import quote, quote_plus

HIDDEN = "[hidden]"
_SHORTEST = 8

_NAMED = re.compile(
    r"""
    (?P<kept>
        (?:
            (?:api[-_ ]?key|access[-_ ]?key|private[-_ ]?key|secret|token|passw(?:or)?d|passphrase
              |passcode|pwd|credential|signature|authorization|cookie|jwt)
            [\w-]{0,40} [\\"']{0,4} \s{0,3} [:=][=>]? \s{0,3}
            (?:(?:bearer|basic|token)\s{1,3})?
          | (?<=[?&;]) (?:key|sig|auth)=
        )
        (?:[bru]{0,2} (?P<quote>\\{0,3}["']))?+
    )
    (?(quote)
        (?: (?: (?!(?<!\\)(?P=quote)) [^\n] )+   # up to the same quote, or to the end of the line
          | (?P=quote)+ [^\s,;.:)\]}>] [^\n]* )  # more than one quote: up to the end of the line
      | (?: (?!\[hidden\]) [\[({] [^\n]*         # a list or a table: up to the end of the line
          | [^\s&]+ )                            # anything else: up to a space or a parameter
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)
_HEADER = re.compile(r"(?P<kept>\b(?:authorization|cookie): ?)(?=\S)[^\n]+", re.IGNORECASE)
_BEARER = re.compile(r"(?P<kept>\bbearer\s{1,3})(?=\S*\d)[\w.~+/=-]{8,}", re.IGNORECASE)
_USER_IN_ADDRESS = re.compile(
    r"""
    (?P<kept>://)
    (?: [^\s/?\#]{1,200}
      | [^\s/?\#:]{0,100} : (?!\d{1,5}[/?\#]) [^\s@]{1,200}   # a password with a slash, no port
    )
    (?: @ \S{0,200} )?                                        # up to the last @ of the word
    (?=@)
    """,
    re.VERBOSE,
)


class Redactor:
    """Puts ``[hidden]`` in the place of every secret that it finds."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """``secrets`` are the exact texts to hide, for example the keys that the program uses."""
        forms = set()
        for secret in secrets:
            if len(secret) < _SHORTEST:
                raise ValueError(
                    f"a secret has fewer than {_SHORTEST} characters; hiding it would also hide "
                    "ordinary words"
                )
            forms |= {secret, repr(secret)[1:-1], json.dumps(secret)[1:-1]}
            forms |= {quote(secret), quote(secret, safe=""), quote_plus(secret)}
        longest_first = sorted(forms, key=len, reverse=True)
        known = re.compile("|".join(map(re.escape, longest_first)), re.IGNORECASE)
        self._known = known if forms else None

    def clean(self, text: str) -> str:
        """Return the text without the registered secrets and without what looks like one."""
        if self._known is not None:
            text = self._known.sub(HIDDEN, text)
        for pattern in (_HEADER, _NAMED, _BEARER, _USER_IN_ADDRESS):
            text = pattern.sub(rf"\g<kept>{HIDDEN}", text)
        return text


class RedactingFormatter(logging.Formatter):
    """Cleans the finished text of another formatter, with the traceback in it."""

    def __init__(self, inner: logging.Formatter, redactor: Redactor) -> None:
        super().__init__()
        self._inner = inner
        self._redactor = redactor

    def format(self, record: logging.LogRecord) -> str:
        """Return the text that is written to the log.

        A log call can have a mistake, such as an argument too few. Then the text shows what the
        call was given. Otherwise logging would print the arguments itself, with the secrets.
        """
        try:
            text = self._inner.format(record)
        except Exception as error:  # noqa: BLE001 - the text of an argument can raise anything
            text = (
                f"{record.levelname}: a log call at {record.pathname}:{record.lineno} has a "
                f"mistake ({error!r}): {record.msg!r} with {record.args!r}"
            )
        return self._redactor.clean(text)


def redact_logs(logger: logging.Logger, secrets: Iterable[str] = ()) -> None:
    """Clean everything that the handlers of this logger write from now on.

    Call it once, right after the logging is set up. Usually ``logger`` is
    ``logging.getLogger()``.
    """
    if not logger.handlers:
        raise ValueError("this logger has no handlers yet; set up the logging first")
    redactor = Redactor(secrets)
    for handler in logger.handlers:
        handler.setFormatter(RedactingFormatter(handler.formatter or logging.Formatter(), redactor))
