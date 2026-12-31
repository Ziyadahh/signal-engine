"""Does a stop hold, for the right strategies, whatever goes wrong?"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

import pytest

from signal_engine import _durable
from signal_engine.safety import (
    EmergencyStop,
    Release,
    StopNotWrittenError,
    TradingStoppedError,
)

STRATEGIES = ("trend", "value")


@pytest.fixture
def directory(tmp_path: Path) -> Path:
    directory = tmp_path / "stops"
    directory.mkdir()
    return directory


@pytest.fixture
def switch(directory: Path) -> EmergencyStop:
    return EmergencyStop(directory, STRATEGIES)


def stopped(switch: EmergencyStop) -> list[str]:
    return [name for name in STRATEGIES if switch.is_stopped(name)]


def test_without_a_stop_trading_goes_on(switch: EmergencyStop) -> None:
    assert switch.is_stopped("trend") is False
    assert switch.reasons("trend") == ()
    switch.require_running("trend")


def test_a_stop_for_everything_stops_every_strategy(switch: EmergencyStop) -> None:
    switch.stop("the prices are from yesterday", by="price check")
    assert switch.is_stopped("trend") is True
    assert stopped(switch) == ["trend", "value"]
    with pytest.raises(TradingStoppedError, match=r"value is stopped: .*from yesterday") as caught:
        switch.require_running("value")
    assert len(caught.value.reasons) == 1


def test_a_stop_for_one_strategy_leaves_the_others_alone(switch: EmergencyStop) -> None:
    switch.stop("lost too much today", by="loss check", strategy="trend")
    assert stopped(switch) == ["trend"]


def test_a_stop_holds_after_a_restart(switch: EmergencyStop, directory: Path) -> None:
    switch.stop("lost too much today", by="loss check", strategy="trend")
    assert stopped(EmergencyStop(directory, STRATEGIES)) == ["trend"]


def test_only_the_user_of_the_program_can_read_the_reason(
    switch: EmergencyStop, directory: Path
) -> None:
    switch.stop("the broker shows another amount", by="account check")
    (file,) = directory.iterdir()
    assert file.stat().st_mode & 0o777 == 0o600


def test_a_smaller_stop_and_its_release_never_lift_the_bigger_one(switch: EmergencyStop) -> None:
    switch.stop("something is wrong", by="a person")
    switch.stop("lost too much today", by="loss check", strategy="trend")
    assert len(switch.reasons("trend")) == 2
    switch.release("the loss was a wrong price", by="a person", strategy="trend")
    assert stopped(switch) == ["trend", "value"]


def test_the_release_of_the_bigger_stop_does_not_lift_the_smaller_one(
    switch: EmergencyStop,
) -> None:
    switch.stop("lost too much today", by="loss check", strategy="trend")
    switch.stop("something is wrong", by="a person")
    switch.release("found it", by="a person")
    assert stopped(switch) == ["trend"]


@pytest.mark.parametrize(
    "name",
    ["all.stop", "ALL.stop", "all", "all copy.stop", "tredn.stop", "trend copy.stop", "notes.txt"],
)
def test_a_file_made_by_hand_stops_everything_even_with_a_typing_mistake(
    switch: EmergencyStop, directory: Path, name: str
) -> None:
    (directory / name).touch()
    assert stopped(switch) == ["trend", "value"]
    assert switch.reasons("trend") == (f"{name}: no reason given",)


@pytest.mark.parametrize("name", ["trend", "trend.stop", "trend.txt"])
def test_a_file_made_by_hand_can_stop_one_strategy(
    switch: EmergencyStop, directory: Path, name: str
) -> None:
    (directory / name).write_text("the numbers\nlook odd\n")
    assert stopped(switch) == ["trend"]
    assert switch.reasons("trend") == (f"{name}: the numbers look odd",)


def test_hidden_files_of_the_system_are_no_stop(switch: EmergencyStop, directory: Path) -> None:
    (directory / ".DS_Store").touch()
    assert stopped(switch) == []


def test_a_missing_directory_means_stopped(tmp_path: Path) -> None:
    """The quickest way out is to make a new one, and that would lift the stops of the lost one."""
    switch = EmergencyStop(tmp_path / "typing mistake", STRATEGIES)
    assert stopped(switch) == ["trend", "value"]
    (reason,) = switch.reasons("trend")
    assert "cannot be read" in reason
    assert reason.endswith("If it is lost, look for it first: a new one has none of its stops")


def test_the_directory_can_be_given_as_text(switch: EmergencyStop, directory: Path) -> None:
    switch.stop("lost too much today", by="loss check", strategy="trend")
    assert stopped(EmergencyStop(str(directory), STRATEGIES)) == ["trend"]


@pytest.mark.parametrize("kind", [str, Path])
def test_an_empty_setting_is_not_taken_for_a_directory(kind: Callable[[str], Path | str]) -> None:
    """A setting that is missing often reads as "", and as a path that means "right here"."""
    with pytest.raises(ValueError, match="needs a directory"):
        EmergencyStop(kind(""), STRATEGIES)


def test_the_current_directory_can_be_named(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (directory / "all.stop").touch()
    monkeypatch.chdir(directory)
    for here in (".", Path.cwd()):
        assert stopped(EmergencyStop(here, STRATEGIES)) == ["trend", "value"]


def test_a_directory_that_cannot_be_read_means_stopped(
    switch: EmergencyStop, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_: Path) -> NoReturn:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "iterdir", refuse)
    with pytest.raises(TradingStoppedError, match="Permission denied"):
        switch.require_running("trend")


def test_a_stop_whose_text_cannot_be_read_is_still_a_stop(
    switch: EmergencyStop, directory: Path
) -> None:
    (directory / "trend.stop").mkdir()
    assert "cannot be read" in switch.reasons("trend")[0]
    assert stopped(switch) == ["trend"]


def test_an_unknown_strategy_is_always_stopped(switch: EmergencyStop) -> None:
    with pytest.raises(TradingStoppedError, match="not one of the known strategies"):
        switch.require_running("tredn")


def test_a_stop_for_an_unknown_strategy_stops_everything(switch: EmergencyStop) -> None:
    switch.stop("lost too much today", by="loss check", strategy="tredn")
    assert stopped(switch) == ["trend", "value"]
    assert "meant for the unknown strategy 'tredn'" in switch.reasons("value")[0]


def disk_full(*_: object) -> NoReturn:
    raise OSError(28, "No space left on device")


def test_a_stop_that_cannot_be_written_holds_in_this_program_and_is_reported(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    messages: list[str] = []
    switch = EmergencyStop(directory, STRATEGIES, notify=messages.append)
    with monkeypatch.context() as broken:
        broken.setattr(os, "open", disk_full)
        with pytest.raises(StopNotWrittenError):
            switch.stop("something is wrong", by="a person", strategy="trend")
    assert stopped(switch) == ["trend"]
    assert "NOT stopped in other programs" in messages[0]
    assert stopped(EmergencyStop(directory, STRATEGIES)) == []


def test_a_stop_that_could_not_be_written_can_be_released(
    switch: EmergencyStop, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as broken:
        broken.setattr(os, "open", disk_full)
        for strategy in (None, "trend"):
            with pytest.raises(StopNotWrittenError):
                switch.stop("something is wrong", by="a person", strategy=strategy)
    assert "something is wrong" in switch.release("found it", by="a person").lifted[0]
    assert stopped(switch) == ["trend"]
    switch.release("found it", by="a person", strategy="trend")
    assert stopped(switch) == []


@pytest.mark.parametrize("step", ["write_all", "flush", "flush_directory"])
def test_a_stop_without_its_text_holds_everywhere_and_the_message_says_so(
    directory: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    messages: list[str] = []
    monkeypatch.setattr(_durable, step, disk_full)
    switch = EmergencyStop(directory, STRATEGIES, notify=messages.append)
    switch.stop("something is wrong", by="a person", strategy="trend")
    assert stopped(EmergencyStop(directory, STRATEGIES)) == ["trend"]
    assert len(switch.reasons("trend")) == 1
    assert "NOT stopped" not in messages[0]
    assert "something is wrong" in messages[0]
    assert "No space left on device" in messages[0]


def test_when_it_is_unclear_whether_the_file_is_there_the_alarm_is_raised(
    switch: EmergencyStop, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object, **__: object) -> NoReturn:
        raise PermissionError(13, "Permission denied")

    with monkeypatch.context() as broken:
        broken.setattr(os, "open", refuse)
        broken.setattr(Path, "stat", refuse)
        with pytest.raises(StopNotWrittenError):
            switch.stop("something is wrong", by="a person")
    assert stopped(switch) == ["trend", "value"]


def test_a_stop_is_stored_before_the_message_goes_out(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps: list[str] = []
    monkeypatch.setattr(_durable, "flush", lambda _: steps.append("the file"))
    monkeypatch.setattr(_durable, "flush_directory", lambda _: steps.append("its name"))
    switch = EmergencyStop(directory, STRATEGIES, notify=lambda _: steps.append("the message"))
    switch.stop("something is wrong", by="a person")
    assert steps == ["the file", "its name", "the message"]


def test_no_file_is_left_open(switch: EmergencyStop) -> None:
    before = len(list(Path("/dev/fd").iterdir()))
    switch.stop("something is wrong", by="a person")
    switch.release("found it", by="a person")
    assert len(list(Path("/dev/fd").iterdir())) == before


def test_the_stop_is_in_force_before_the_message_goes_out(directory: Path) -> None:
    seen: list[bool] = []
    other_program = EmergencyStop(directory, STRATEGIES)
    switch = EmergencyStop(
        directory, STRATEGIES, notify=lambda _: seen.append(other_program.is_stopped("trend"))
    )
    switch.stop("something is wrong", by="a person")
    assert seen == [True]


def test_a_chat_that_is_down_does_not_undo_the_stop(
    directory: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def chat_is_down(_: str) -> NoReturn:
        raise ConnectionError("no route to the chat")

    switch = EmergencyStop(directory, STRATEGIES, notify=chat_is_down)
    with caplog.at_level(logging.WARNING):
        switch.stop("something is wrong", by="a person")
    assert stopped(switch) == ["trend", "value"]
    assert "something is wrong" in caplog.text
    assert "no route to the chat" in caplog.text


def test_a_release_keeps_the_file_and_says_who_did_it(directory: Path) -> None:
    messages: list[str] = []
    switch = EmergencyStop(directory, STRATEGIES, notify=messages.append)
    switch.stop("the prices are from yesterday", by="price check")
    (directory / "notes.txt").touch()
    released = switch.release("new prices are here", by="a person")
    assert [line.partition(": ")[2] for line in released.lifted][1:] == ["no reason given"]
    assert "by price check: the prices are from yesterday" in released.lifted[0]
    assert "new prices are here" not in released.lifted[0]
    assert released.still_stopped == ()
    assert stopped(switch) == []
    texts = [file.read_text() for file in sorted((directory / "released").iterdir())]
    assert "by price check: the prices are from yesterday\n" in texts[0]
    assert "by a person: new prices are here\n" in texts[0]
    assert "released" in messages[-1]
    assert "till stopped" not in messages[-1]


def test_the_next_stop_can_be_released_as_well(switch: EmergencyStop) -> None:
    for _ in range(2):
        switch.stop("something is wrong", by="a person")
        assert stopped(switch) == ["trend", "value"]
        switch.release("found it", by="a person")
        assert stopped(switch) == []


def test_a_release_without_a_stop_does_nothing(directory: Path) -> None:
    messages: list[str] = []
    switch = EmergencyStop(directory, STRATEGIES, notify=messages.append)
    assert switch.release("just to be sure", by="a person") == Release((), ())
    assert messages == []


def test_a_release_says_what_is_still_stopped(directory: Path) -> None:
    messages: list[str] = []
    switch = EmergencyStop(directory, STRATEGIES, notify=messages.append)
    switch.stop("something is wrong", by="a person")
    switch.stop("lost too much today", by="loss check", strategy="trend")
    released = switch.release("found it", by="a person")
    assert released.still_stopped == switch.reasons("trend")
    assert "Still stopped: trend." in messages[-1]
    assert "lost too much today" in messages[-1]


def test_a_program_never_lifts_a_stop_of_a_strategy_that_only_another_one_lists(
    directory: Path,
) -> None:
    messages: list[str] = []
    trend_program = EmergencyStop(directory, ["trend"], notify=messages.append)
    value_program = EmergencyStop(directory, ["value"])
    value_program.stop("the prices look wrong", by="the morning check", strategy="value")
    trend_program.stop("a drill", by="a person")
    released = trend_program.release("the drill is over", by="a person")
    assert value_program.is_stopped("value")
    assert len(released.lifted) == 1
    assert "a drill" in released.lifted[0]
    assert released.still_stopped == trend_program.reasons("trend")
    assert "the prices look wrong" in messages[-1]


def test_a_stop_of_a_strategy_that_is_not_listed_here_stops_everything(
    switch: EmergencyStop, directory: Path
) -> None:
    """Perhaps the strategy got a new name, and this stop was meant for it."""
    EmergencyStop(directory, ["momentum"]).stop("a loss", by="a check", strategy="momentum")
    assert stopped(switch) == ["trend", "value"]
    (reason,) = switch.reasons("trend")
    assert "'momentum' is not listed here" in reason
    EmergencyStop(directory, ["momentum"]).release("a check", by="a person", strategy="momentum")
    assert stopped(switch) == []


def test_a_new_stop_in_the_middle_of_a_release_stays(
    switch: EmergencyStop, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    switch.stop("the prices are from yesterday", by="price check")
    other_program = EmergencyStop(directory, STRATEGIES)
    real_rename = Path.rename

    def stop_again_first(file: Path, target: Path) -> Path:
        other_program.stop("lost too much today", by="loss check")
        return real_rename(file, target)

    monkeypatch.setattr(Path, "rename", stop_again_first)
    switch.release("new prices are here", by="a person")
    assert "lost too much today" in switch.reasons("trend")[0]


def test_a_release_that_fails_lifts_nothing(
    switch: EmergencyStop, monkeypatch: pytest.MonkeyPatch
) -> None:
    switch.stop("something is wrong", by="a person")

    def refuse(*_: object) -> NoReturn:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "rename", refuse)
    with pytest.raises(PermissionError):
        switch.release("found it", by="a person")
    assert stopped(switch) == ["trend", "value"]


@pytest.mark.parametrize(("reason", "by"), [("", "a person"), ("found it", " ")])
def test_a_release_needs_a_reason_and_a_name(switch: EmergencyStop, reason: str, by: str) -> None:
    switch.stop("something is wrong", by="a person")
    with pytest.raises(ValueError, match="needs a reason and a name"):
        switch.release(reason, by=by)
    assert stopped(switch) == ["trend", "value"]


def test_an_unknown_strategy_cannot_be_released(switch: EmergencyStop) -> None:
    with pytest.raises(ValueError, match="not one of the known strategies"):
        switch.release("found it", by="a person", strategy="tredn")


@pytest.mark.parametrize("name", ["all", "released", "Trend", "my.trend", "a/b", ""])
def test_names_that_would_be_ambiguous_are_refused(directory: Path, name: str) -> None:
    rule = "use only a-z, 0-9, _ and -, but neither 'all' nor 'released'"
    with pytest.raises(ValueError, match=f"^{name!r} cannot be the name of a strategy: {rule}"):
        EmergencyStop(directory, [name])
