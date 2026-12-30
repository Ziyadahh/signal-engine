"""Do secrets stay out of the log, also when an error text brings them along?"""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from urllib.parse import quote

import pytest
from hypothesis import given
from hypothesis import strategies as st

from signal_engine.safety import HIDDEN, Redactor, redact_logs

FAKE = "made-up-value-123"


@pytest.fixture
def log() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    logger = logging.getLogger("an example")
    logger.propagate = False
    output = io.StringIO()
    logger.addHandler(logging.StreamHandler(output))
    yield logger, output
    logger.handlers.clear()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            f"GET /prices?symbol=ABC&apikey={FAKE}&days=5",
            "GET /prices?symbol=ABC&apikey=[hidden]&days=5",
        ),
        (f"https://example.test/?api_token={FAKE}", "https://example.test/?api_token=[hidden]"),
        (f"https://example.test/?key={FAKE} failed", "https://example.test/?key=[hidden] failed"),
        (f"{{'api_key': '{FAKE}', 'days': 5}}", "{'api_key': '[hidden]', 'days': 5}"),
        (f'{{"client_secret": "{FAKE}"}}', '{"client_secret": "[hidden]"}'),
        ('password="two words" user=me', 'password="[hidden]" user=me'),
        (f"BROKER_SECRET_KEY={FAKE}", "BROKER_SECRET_KEY=[hidden]"),
        (f"the API key: {FAKE}", "the API key: [hidden]"),
        (f"password == '{FAKE}'", "password == '[hidden]'"),
        (f"X-Api-Key: {FAKE}", "X-Api-Key: [hidden]"),
        (f"token: Bearer {FAKE}", "token: Bearer [hidden]"),
        (f"sent with bearer {FAKE}", "sent with bearer [hidden]"),
        (f"postgresql://me:{FAKE}@db.example.test/x", "postgresql://[hidden]@db.example.test/x"),
        (f"https://{FAKE}@git.example.test/x", "https://[hidden]@git.example.test/x"),
    ],
)
def test_what_looks_like_a_secret_is_hidden(text: str, expected: str) -> None:
    assert Redactor().clean(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "password='hunter\"2-the-tail'",
        "password='hunter\\'2-the-tail'",
        "password='no quote at the end, the-tail",
        "password=hunter,2-the-tail",
        "password=hunter;2-the-tail",
        "password=hunter(2)-the-tail",
        "{'password': 'hunter\\\\2-the-tail'}",
        "{'password': b'two words, the-tail'}",
        "{'token': {'value': 'two words, the-tail'}}",
        "Authorization: ApiKey hunter2-the-tail",
        "Authorization: Digest username=me, response=2-the-tail",
        "Cookie: days=5; session=2-the-tail",
        "postgresql://me:hunter/2-the-tail@db.example.test/x",
        "postgresql://me:hunter@2-the-tail@db.example.test/x",
        f"postgresql://me:{FAKE}/1@2-the-tail@localhost/x",
        f"postgresql://me:{FAKE}@1/2-the-tail@localhost/x",
        'password="""hunter2-the-tail"""',
        "password=''hunter2-the-tail''",
        '"{""password"": ""hunter2-the-tail""}"',
        "credentials=me:hunter2-the-tail",
        "the passcode: hunter2-the-tail",
        "jwt=hunter2-the-tail",
        "https://example.test/?days=5&sig=hunter2-the-tail",
        "https://example.test/?auth=hunter2-the-tail",
    ],
)
def test_the_end_of_a_secret_is_hidden_too(text: str) -> None:
    """An earlier version stopped at the first unusual sign and wrote the rest to the log."""
    cleaned = Redactor().clean(text)
    assert HIDDEN in cleaned
    assert "the-tail" not in cleaned


@given(st.text(min_size=1, max_size=40).filter(lambda text: not text.endswith("\\")))
def test_a_named_secret_leaves_no_trace_in_json_and_in_a_dictionary(secret: str) -> None:
    table = {"password": secret, "days": 5}
    clean = Redactor().clean
    assert clean(json.dumps(table)) == '{"password": "[hidden]", "days": 5}'
    assert json.loads(clean(json.dumps(json.dumps(table)))) == clean(json.dumps(table))
    assert clean(repr(table)).replace('"', "'") == "{'password': '[hidden]', 'days': 5}"


@pytest.mark.parametrize(
    "text",
    [
        "the order 'monday buy ABC' was claimed before",
        "Unexpected token '<' at position 0",
        "the bearer certificate was lost",
        "a person changed the password at 10:00",
        "https://example.test/@a-name/page",
        "https://example.test:8080/@a-name/page",
        "https://example.test?mail=me@example.test",
        "key: monday, value: 5",
        'the program was started with password=""',
        "started with password='' and days=5",
        '{"password": "", "days": 5}',
        "the design=5 of the author=me",
    ],
)
def test_ordinary_text_stays_as_it_is(text: str) -> None:
    assert Redactor().clean(text) == text


secret = st.text(min_size=8, max_size=40).filter(lambda text: text.strip() == text)


@given(before=st.text(max_size=20), secret=secret, after=st.text(max_size=20))
def test_a_registered_secret_never_comes_through(before: str, secret: str, after: str) -> None:
    redactor = Redactor([secret])
    for form in (
        secret,
        repr(secret)[1:-1],
        json.dumps(secret)[1:-1],
        quote(secret),
        quote(secret, safe=""),
        quote(secret, safe="").lower(),
    ):
        assert redactor.clean(form) == HIDDEN
        assert form not in redactor.clean(f"{before}{form}{after}").replace(HIDDEN, "\0")


@given(st.text(max_size=80), st.sampled_from(["api_key=", "Cookie: ", "'token': ", "https://me:"]))
def test_cleaning_twice_changes_nothing_more(text: str, name: str) -> None:
    redactor = Redactor([FAKE])
    once = redactor.clean(f"{text} {name}{text} {FAKE}")
    assert redactor.clean(once) == once


def test_a_longer_secret_is_hidden_as_a_whole() -> None:
    redactor = Redactor(["abcdefgh", "abcdefgh-and-more"])
    assert redactor.clean("it was abcdefgh-and-more today") == "it was [hidden] today"


def test_a_secret_that_is_too_short_is_refused_without_repeating_it() -> None:
    with pytest.raises(ValueError, match="fewer than 8 characters") as caught:
        Redactor(["abc123"])
    assert "abc123" not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    ["token" * 20_000, "a-" * 50_000, "api_key" + " " * 100_000, "://a:" * 20_000, "\\" * 100_000],
    ids=["names", "dashes", "spaces", "addresses", "backslashes"],
)
def test_a_long_text_is_cleaned_in_reasonable_time(text: str) -> None:
    """A careless pattern needs minutes for these."""
    assert Redactor([FAKE]).clean(text) == text


def test_a_secret_in_an_error_is_missing_from_the_traceback(
    log: tuple[logging.Logger, io.StringIO],
) -> None:
    """The mistake of the first repair: the message was clean, the traceback was not."""
    logger, output = log
    redact_logs(logger, [FAKE])
    try:
        raise ConnectionError(
            f"no answer from https://example.test/{FAKE}/prices?apikey=other-1234"
        )
    except ConnectionError:
        logger.exception("the download of %s failed", FAKE)
    written = output.getvalue()
    assert "ConnectionError: no answer from https://example.test/[hidden]/prices" in written
    assert "the download of [hidden] failed" in written
    assert FAKE not in written
    assert "other-1234" not in written


def test_a_log_call_with_a_mistake_is_logged_without_the_secret(
    log: tuple[logging.Logger, io.StringIO], capsys: pytest.CaptureFixture[str]
) -> None:
    """Two places for arguments, and only one argument: logging would print it as it is."""
    logger, output = log
    redact_logs(logger, [FAKE])
    logger.error("%s failed after %d tries", f"https://example.test/{FAKE}")  # noqa: PLE1206
    written = output.getvalue()
    assert "has a mistake (TypeError(" in written
    assert "'%s failed after %d tries'" in written
    assert "https://example.test/[hidden]" in written
    assert f"{__file__}:" in written
    assert FAKE not in written
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("raise_exceptions", [True, False])
def test_a_handler_that_cannot_write_is_the_limit_that_the_text_names(
    log: tuple[logging.Logger, io.StringIO],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    raise_exceptions: bool,
) -> None:
    logger, output = log
    redact_logs(logger, [FAKE])
    monkeypatch.setattr(logging, "raiseExceptions", raise_exceptions)
    output.close()
    logger.error("the key is %s", FAKE)
    assert (FAKE in capsys.readouterr().err) is raise_exceptions


def test_the_format_of_the_handler_is_kept(log: tuple[logging.Logger, io.StringIO]) -> None:
    logger, output = log
    logger.handlers[0].setFormatter(logging.Formatter("%(levelname)s | %(message)s"))
    redact_logs(logger)
    logger.error("api_key=%s", FAKE)
    assert output.getvalue() == "ERROR | api_key=[hidden]\n"


def test_every_handler_of_the_logger_is_covered(log: tuple[logging.Logger, io.StringIO]) -> None:
    logger, _ = log
    second = io.StringIO()
    logger.addHandler(logging.StreamHandler(second))
    redact_logs(logger, [FAKE])
    logger.error("%s", FAKE)
    assert second.getvalue() == "[hidden]\n"


def test_a_logger_without_handlers_is_refused() -> None:
    with pytest.raises(ValueError, match="no handlers yet"):
        redact_logs(logging.getLogger("not set up yet"))
