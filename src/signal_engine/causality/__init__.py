"""Does an indicator use data from the future? One line in a test answers it.

``assert_causal(my_indicator, prices)`` runs the indicator again on shortened data, on data with
another future and on data with a gap or a crash, and fails when an old value moves.
"""

from signal_engine.causality.planted import PLANTED_LEAKS
from signal_engine.causality.replay import assert_causal, find_leaks
from signal_engine.causality.report import (
    Change,
    Failure,
    Leak,
    LookAheadError,
    Planted,
    RareDay,
    Report,
)

__all__ = [
    "PLANTED_LEAKS",
    "Change",
    "Failure",
    "Leak",
    "LookAheadError",
    "Planted",
    "RareDay",
    "Report",
    "assert_causal",
    "find_leaks",
]
