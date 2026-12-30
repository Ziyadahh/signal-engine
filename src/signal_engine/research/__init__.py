"""Was it skill, or would chance have done the same?"""

from signal_engine.research.coin_race import (
    KnownAnswer,
    chance_to_win,
    coin_days,
    expected_days,
    known_answer,
)
from signal_engine.research.evaluation import (
    EvaluationResults,
    EvaluationRules,
    simulate_evaluation,
)
from signal_engine.research.random_entry import (
    NotTestableError,
    TimingResult,
    compare_with_random_days,
)

__all__ = [
    "EvaluationResults",
    "EvaluationRules",
    "KnownAnswer",
    "NotTestableError",
    "TimingResult",
    "chance_to_win",
    "coin_days",
    "compare_with_random_days",
    "expected_days",
    "known_answer",
    "simulate_evaluation",
]
