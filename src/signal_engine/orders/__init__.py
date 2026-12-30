"""Send an order at most once, and doubt what the broker says.

The steps of a trading day, in the order in which ``examples/a_trading_day.py`` takes them:

1. ``market.ExchangeCalendar.why_closed``: is the exchange open?
2. ``require_account``: is this the account that was meant?
3. ``check_answer``: do the numbers of the broker fit together?
4. ``safety.EmergencyStop.require_running``: may this strategy trade?
5. ``send_once``: claim the order, ask the stop once more, send, compare the receipt with the
   order, and note the answer.

After a crash in the middle of an order ``send_once`` refuses to send anything until its answer
is noted. ``examples/crash_between_claim_and_send.py`` shows how.
"""

from signal_engine.orders.account import WrongAccountError, expected_account, require_account
from signal_engine.orders.broker_answers import (
    AccountAnswer,
    AnswerInDoubtError,
    Holding,
    Tolerance,
    check_answer,
)
from signal_engine.orders.ledger import (
    AlreadyClaimedError,
    AskTheBrokerError,
    Claim,
    ClaimLedger,
    LedgerError,
    Outcome,
    StillSendingError,
)
from signal_engine.orders.order import Order, Receipt, Side
from signal_engine.orders.submit import OrderRefusedError, send_once

__all__ = [
    "AccountAnswer",
    "AlreadyClaimedError",
    "AnswerInDoubtError",
    "AskTheBrokerError",
    "Claim",
    "ClaimLedger",
    "Holding",
    "LedgerError",
    "Order",
    "OrderRefusedError",
    "Outcome",
    "Receipt",
    "Side",
    "StillSendingError",
    "Tolerance",
    "WrongAccountError",
    "check_answer",
    "expected_account",
    "require_account",
    "send_once",
]
