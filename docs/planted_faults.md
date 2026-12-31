# Planted faults

Would the tests notice if the code were wrong? Each row is a small fault that was put
into a copy of the package on purpose. The tests of that module then ran, and the one on
the right failed first. This is mutation testing with faults picked by hand.

`python tools/planted_faults.py` plants all faults again and writes this page. The faults
are in [faults.toml](../tests/planted_faults/faults.toml), and `pytest -m planted_faults`
fails when one of them is not noticed. The tests are named in plain words here. In the
file the name begins with `test_` and has underscores.

## [_durable.py](../src/signal_engine/_durable.py)

| With this fault | this test fails |
| --- | --- |
| a long line is written only in part | [a drive that takes little at a time gets the whole text](../tests/orders/test_durable.py) |
| the drive is never asked to store what it has in its buffer | [the strong flush is used where it exists](../tests/orders/test_durable.py) |
| where the strong flush is not known, there is none at all | [the usual flush is used where the strong one is not known](../tests/orders/test_durable.py) |
| an error of the drive is taken for a success | [an error of the drive is not a missing command](../tests/orders/test_durable.py) |
| two processes can hold the lock at the same time | [a lock is free again when its file is closed](../tests/orders/test_durable.py) |
| a lock that is about to be given back is not waited for | [a lock that is given back in time is taken](../tests/orders/test_durable.py) |

## [causality/compare.py](../src/signal_engine/causality/compare.py)

| With this fault | this test fails |
| --- | --- |
| a number where there was none before is no difference | [an empty value equals only an empty value](../tests/causality/test_compare.py) |
| a row that disappears is passed over | [text and missing columns are compared as well](../tests/causality/test_compare.py) |
| the newest row is left out of the comparison | [several columns are all watched](../tests/causality/test_compare.py) |
| the last difference is reported and not the first | [the earliest row is named first](../tests/causality/test_compare.py) |

## [causality/dates.py](../src/signal_engine/causality/dates.py)

| With this fault | this test fails |
| --- | --- |
| a date that is still text is taken for a word | [an honest function passes with every form of a date](../tests/causality/test_dates.py) |
| a date that is written as a number is raised like a price | [an honest function passes with every form of a date](../tests/causality/test_dates.py) |
| a volume of 20 million is taken for a date | [a volume that is a day in most rows does not put the table out of order](../tests/causality/test_dates.py) |
| a price that is still text is taken for a date | [texts that can be mistaken for dates are still swapped](../tests/causality/test_dates.py) |
| a table of two assets, one under the other, is checked although its dates start again | [a table whose newest row comes first is refused](../tests/causality/test_dates.py) |
| a table in order is refused, because another date in it runs backwards | [functions that need dates in order pass](../tests/causality/test_dates.py) |
| the time of the day's high stays as it is, so a position may know it in the morning | [a time of the day in a daily table is something that happened](../tests/causality/test_dates.py) |
| the times of a day with several rows are swapped, and an honest function fails | [an honest function passes when date and time are two columns](../tests/causality/test_dates.py) |

## [causality/replay.py](../src/signal_engine/causality/replay.py)

| With this fault | this test fails |
| --- | --- |
| a clean report is silent about a second date that a position could not know | [a second date of the own row gets a line in the report](../tests/causality/test_dates.py) |
| a position may use the close of its own day | [a position that uses its own close is caught as a position](../tests/causality/test_replay.py) |
| an error of the function is kept quiet | [an error on short data is reported with the way out](../tests/causality/test_replay.py) |
| a result that does not fit short data ends the check without a report | [a window that is longer than the data is reported with the way out](../tests/causality/test_replay.py) |
| a function that never looks at its data passes | [a function that ignores its argument is refused](../tests/causality/test_replay.py) |
| a function that gives random numbers is checked all the same | [a function with random results is refused](../tests/causality/test_replay.py) |
| the rare days come before a long average has its first value | [the rare days come after long averages have settled](../tests/causality/test_changes.py) |
| a table whose newest row comes first is checked all the same | [a table whose newest row comes first is refused](../tests/causality/test_dates.py) |
| an honest rank among assets is called a leak, and nothing points to the table | [a rank among assets gets the hint to put each of them into a column](../tests/causality/test_dates.py) |
| a clean report is silent about the dates that never changed | [a position may use the time of its own row when a day has several](../tests/causality/test_dates.py) |
| a function that refuses a gap passes without a word about it | [a function that refuses rare days passes and the report says it](../tests/causality/test_changes.py) |

## [causality/changes.py](../src/signal_engine/causality/changes.py)

| With this fault | this test fails |
| --- | --- |
| later rows are raised and lowered, but never swapped for other ones | [a leak of the shape of a bar is only seen when rows are swapped](../tests/causality/test_replay.py) |
| the dates are swapped together with the rows | [functions that need dates in order pass](../tests/causality/test_dates.py) |
| no price is ever missing in the test | [a hidden leak is found on a rare day and only there](../tests/causality/test_changes.py) |
| the crash is over on the next day | [each rare day is what its name says](../tests/causality/test_changes.py) |

## [causality/report.py](../src/signal_engine/causality/report.py)

| With this fault | this test fails |
| --- | --- |
| a function that failed on the way counts as clean | [an error alone is no pass](../tests/causality/test_report.py) |
| a report counts as true although it lists a leak | [a report is neither true nor false](../tests/causality/test_report.py) |
| the report does not say that rows were left out | [rows that were left out are mentioned](../tests/causality/test_report.py) |
| a clean report is silent about what it does not cover | [a clean report says what was checked and what was not](../tests/causality/test_report.py) |
| the report names the shortest distance and not the longest | [the longest distance is the one that counts](../tests/causality/test_report.py) |
| a function that reads seconds since 1970 fails, and nothing points to them | [seconds since 1970 get the hint to turn them into dates](../tests/causality/test_dates.py) |

## [causality/planted.py](../src/signal_engine/causality/planted.py)

| With this fault | this test fails |
| --- | --- |
| the planted shift goes back in time, so it is no leak | [every planted leak is caught in every indicator](../tests/causality/test_replay.py) |
| the planted window looks back only, so it is no leak | [every planted leak is caught in every indicator](../tests/causality/test_replay.py) |

## [orders/account.py](../src/signal_engine/orders/account.py)

| With this fault | this test fails |
| --- | --- |
| a broker that names no account is trusted | [an answer without an account is refused](../tests/orders/test_account.py) |
| any account will do | [another account is refused without naming it](../tests/orders/test_account.py) |
| the help text of a function prints all keys of the environment | [the help text does not show the environment](../tests/orders/test_account.py) |
| a setting that is missing becomes an empty account id | [an account that is not set is an error](../tests/orders/test_account.py) |

## [orders/broker_answers.py](../src/signal_engine/orders/broker_answers.py)

| With this fault | this test fails |
| --- | --- |
| the equity does not have to fit the cash and the holdings | [a list that shows too little is refused](../tests/orders/test_broker_answers.py) |
| an account may lose half of its value overnight | [a move that is too big for one day is refused](../tests/orders/test_broker_answers.py) |
| holdings may vanish without a sale | [hidden shares are noticed although all numbers agree](../tests/orders/test_broker_answers.py) |
| a small sale explains any change | [a sale does not hide that other shares are missing](../tests/orders/test_broker_answers.py) |

## [orders/ledger.py](../src/signal_engine/orders/ledger.py)

| With this fault | this test fails |
| --- | --- |
| a new order can be claimed while the last one has no answer | [while a claim is open nothing else can be claimed](../tests/orders/test_ledger.py) |
| an order that was not sent can be claimed once more | [a key can be claimed once whatever became of it](../tests/orders/test_ledger.py) |
| a ledger that is missing is replaced by an empty one | [a missing ledger is not a fresh start](../tests/orders/test_ledger.py) |
| the name of a new ledger can get lost in a power cut | [a new ledger is still there after a power cut](../tests/orders/test_ledger.py) |
| a new ledger gets its name before it is written | [a ledger that could not be started leaves nothing behind](../tests/orders/test_ledger.py) |
| a new ledger has its name for a moment, and no second lock yet | [ctrl c at any line leaves no ledger or a whole one](../tests/orders/test_ledger.py) |
| a new ledger takes the place of one that another program has just made | [when another program creates the ledger first its claims stay](../tests/orders/test_ledger.py) |
| a second lock that was deleted comes back when somebody calls create | [create does not bring back a second lock that was deleted](../tests/orders/test_ledger.py) |
| a claim that lacks only its line break is thrown away | [a damaged ledger is refused and left alone](../tests/orders/test_ledger.py) |
| a whole claim is thrown away when something stands behind it | [a damaged ledger is refused and left alone](../tests/orders/test_ledger.py) |
| whatever stands at the end without a line break is thrown away | [a damaged ledger is refused and left alone](../tests/orders/test_ledger.py) |
| half a line, left by a crash, blocks the ledger for ever | [a crash after any byte never frees an order that may have left](../tests/orders/test_ledger.py) |
| half a line stays in the file when the disk is full | [when the disk is full the file stays as it was](../tests/orders/test_ledger.py) |
| one program can answer for another one that is still sending | [while one program is sending the others wait](../tests/orders/test_ledger.py) |
| another thread of the same program is taken for the one that is sending | [another thread with the same ledger waits as well](../tests/orders/test_ledger.py) |
| a block can be opened inside of another one, which could catch its error | [there is no block inside of a block](../tests/orders/test_ledger.py) |
| a ledger with two names has two second locks | [a ledger with two names has one second lock](../tests/orders/test_ledger.py) |
| a program goes on with the old file when the link leads to another one | [a program stops when the link leads to another file](../tests/orders/test_ledger.py) |
| the advice about a changed link sends every finished order again | [who does what the text about the link says sends nothing twice](../tests/orders/test_processes.py) |
| the advice about a changed link names the directory for the old file, and not its new name | [who does what the text about the link says sends nothing twice](../tests/orders/test_processes.py) |
| a link in the place of the old file is taken for the old file | [who moved the old file away is told what to do as well](../tests/orders/test_processes.py) |
| a program that has seen an order does not miss it in an old copy, and sends it again | [a program that runs notices that an old copy was put back](../tests/orders/test_processes.py) |
| a program does not remember its own last order, only the ones that it has read | [an old copy that is put back during a send is noticed as well](../tests/orders/test_ledger.py) |
| who puts back an old copy without its second file is not told what it lacks | [an old copy that came back without its second file is named too](../tests/orders/test_processes.py) |
| after a move the ledger is called lost, although the link leads to it | [after a move the link is named and not a lost file](../tests/orders/test_ledger.py) |
| a link that cannot be followed is said to lead to another file | [a link that leads to itself is a ledger error](../tests/orders/test_ledger.py) |
| a link that changes while the claim is stored is noticed after the order has left | [a link that changes while the claim is stored sends nothing](../tests/orders/test_submit.py) |
| a program that opens the ledger for each order follows the link to another file | [a program that runs keeps to its first ledger](../tests/orders/test_processes.py) |
| a program goes on without the second lock when it cannot have it | [without the second lock nothing can be claimed](../tests/orders/test_ledger.py) |
| a second lock that was deleted is made again without a word | [a second lock that was deleted during a send is missed](../tests/orders/test_ledger.py) |
| a child process that lives on keeps the lock after the send | [after the answer a child process does not keep the lock](../tests/orders/test_ledger.py) |
| a child process gives the lock back while its parent is still sending | [a child process that is done does not free the lock](../tests/orders/test_ledger.py) |
| a send that gave up frees the lock, and its child is still sending | [a child that a failed send left behind may still be sending](../tests/orders/test_ledger.py) |
| an error that was caught in the block looks like its good end, and frees the lock | [a child that a failed send left behind may still be sending](../tests/orders/test_ledger.py) |
| a child process keeps the lock although the answer is noted | [after the answer a child process does not keep the lock](../tests/orders/test_ledger.py) |
| a line is written that cannot be read again | [what could not be read again is never written](../tests/orders/test_ledger.py) |
| a line that was deleted is not missed | [a damaged ledger is refused and left alone](../tests/orders/test_ledger.py) |
| a claim is written but not stored before the order leaves | [the claim is stored before the order leaves](../tests/orders/test_submit.py) |
| who looks for a lost ledger is not told that an old copy sends orders again | [who puts back an old copy as the text says sends nothing twice](../tests/orders/test_processes.py) |
| who notes an order in an old copy is not told that it needs its old key | [who puts back an old copy as the text says sends nothing twice](../tests/orders/test_processes.py) |
| who creates a ledger for the second time is not told to keep the first one | [create never replaces a ledger](../tests/orders/test_ledger.py) |
| who has two ledgers is not told how to join them, and does it with an editor | [who does what the text about the link says sends nothing twice](../tests/orders/test_processes.py) |
| who takes a bad line out of a ledger is not told that its order would be sent again | [who repairs a damaged ledger as the text says sends nothing twice](../tests/orders/test_processes.py) |
| who finds an empty ledger is not told that its orders would be sent again | [a damaged ledger is refused and left alone](../tests/orders/test_ledger.py) |
| who asks the broker is not told that a no can come too early | [the text says that a no of the broker can come too early](../tests/orders/test_submit.py) |
| a ledger can be swapped for an older copy while it is in use | [a second lock that was replaced meanwhile does not count](../tests/orders/test_ledger.py) |

## [orders/order.py](../src/signal_engine/orders/order.py)

| With this fault | this test fails |
| --- | --- |
| a quantity of zero, or one that is no number, is accepted | [a quantity must be a number above zero](../tests/orders/test_order.py) |
| a value of another type is accepted | [a value of another type is named](../tests/orders/test_order.py) |
| an empty id counts as a proof that the order arrived | [a receipt needs an id](../tests/orders/test_order.py) |

## [orders/submit.py](../src/signal_engine/orders/submit.py)

| With this fault | this test fails |
| --- | --- |
| a lost connection is taken for a refusal | [an unclear end leaves the claim open](../tests/orders/test_submit.py) |
| a receipt for another order is accepted | [a receipt for another order leaves the claim open](../tests/orders/test_submit.py) |
| the emergency stop is not asked before the order leaves | [an order that is held back leaves no open question](../tests/orders/test_submit.py) |
| a check that answers False before the order leaves is taken for a yes | [the last question may not be answered with yes or no](../tests/orders/test_submit.py) |
| when the answer cannot be noted, it looks as if nothing had been sent | [an answer that cannot be noted says what the broker calls the order](../tests/orders/test_submit.py) |
| the lock is free while the order is on its way | [nothing is noted about an order while its program is alive](../tests/orders/test_processes.py) |
| a second order goes out before the claim is made | [the claim is stored before the order leaves](../tests/orders/test_submit.py) |

## [safety/emergency_stop.py](../src/signal_engine/safety/emergency_stop.py)

| With this fault | this test fails |
| --- | --- |
| a directory that cannot be read means that trading goes on | [a missing directory means stopped](../tests/safety/test_emergency_stop.py) |
| who has lost the directory of the stops is not told that a new one lifts them all | [a missing directory means stopped](../tests/safety/test_emergency_stop.py) |
| an empty path is taken for the current directory, where no stop lies | [an empty setting is not taken for a directory](../tests/safety/test_emergency_stop.py) |
| every user of the machine can read why trading was stopped | [only the user of the program can read the reason](../tests/safety/test_emergency_stop.py) |
| a stop for everything stops no strategy | [a stop for everything stops every strategy](../tests/safety/test_emergency_stop.py) |
| a stop with a typing mistake in its name stops nothing | [a file made by hand stops everything even with a typing mistake](../tests/safety/test_emergency_stop.py) |
| the release of one strategy lifts every stop | [a smaller stop and its release never lift the bigger one](../tests/safety/test_emergency_stop.py) |
| a release lifts the stop of a strategy that only another program lists | [a program never lifts a stop of a strategy that only another one lists](../tests/safety/test_emergency_stop.py) |
| a stop that could not be written is forgotten | [a stop that cannot be written holds in this program and is reported](../tests/safety/test_emergency_stop.py) |
| a stop whose text is missing is reported as no stop in other programs | [a stop without its text holds everywhere and the message says so](../tests/safety/test_emergency_stop.py) |
| a strategy that is not listed may trade | [an unknown strategy is always stopped](../tests/safety/test_emergency_stop.py) |

## [safety/redaction.py](../src/signal_engine/safety/redaction.py)

| With this fault | this test fails |
| --- | --- |
| the message is cleaned and the traceback is not | [a secret in an error is missing from the traceback](../tests/safety/test_redaction.py) |
| a log call with a mistake lets logging print the arguments | [a log call with a mistake is logged without the secret](../tests/safety/test_redaction.py) |
| a value in quotes ends at a quote of the other kind | [the end of a secret is hidden too](../tests/safety/test_redaction.py) |
| a value without quotes ends at a comma | [the end of a secret is hidden too](../tests/safety/test_redaction.py) |
| a value in two or three quotes is taken for an empty one | [the end of a secret is hidden too](../tests/safety/test_redaction.py) |
| a password with a slash and an @ keeps its end | [the end of a secret is hidden too](../tests/safety/test_redaction.py) |
| a secret inside of a web address is not recognised | [a registered secret never comes through](../tests/safety/test_redaction.py) |
| the end of a long secret stays when a shorter one begins like it | [a longer secret is hidden as a whole](../tests/safety/test_redaction.py) |
| a password with a name in capital letters stays | [what looks like a secret is hidden](../tests/safety/test_redaction.py) |

## [market/holidays.py](../src/signal_engine/market/holidays.py)

| With this fault | this test fails |
| --- | --- |
| New Year's Day on a Saturday closes the exchange on the Friday before | [the closings match the published list](../tests/market/test_holidays.py) |
| a holiday on a Sunday is not kept on Monday | [the closings match the published list](../tests/market/test_holidays.py) |
| Easter is a week late in a few years | [good friday is two days before easter](../tests/market/test_holidays.py) |
| Juneteenth is kept one year too early | [the closings match the published list](../tests/market/test_holidays.py) |
| Christmas Eve is a full trading day | [the short days match the published list](../tests/market/test_holidays.py) |

## [market/calendar.py](../src/signal_engine/market/calendar.py)

| With this fault | this test fails |
| --- | --- |
| a day that is missing in the list of the provider is a holiday | [the list is asked for again when a new day begins in new york](../tests/market/test_calendar.py) |
| the date is the one of the machine and not the one in New York | [the list is asked for again when a new day begins in new york](../tests/market/test_calendar.py) |
| a wrong list is kept and never asked for again | [after a conflict the provider is asked again](../tests/market/test_calendar.py) |
| a closing that the provider adds later is never heard of | [the list is asked for again when a new day begins in new york](../tests/market/test_calendar.py) |
| a short day ends at the usual time | [the hours know short days and summer time](../tests/market/test_calendar.py) |

## [research/random_entry.py](../src/signal_engine/research/random_entry.py)

| With this fault | this test fails |
| --- | --- |
| trades that fit in one way only get a result | [trades that fit in one way only cannot be tested](../tests/research/test_random_entry.py) |
| the chance can be zero | [the chance is never zero](../tests/research/test_random_entry.py) |
| with few placements the chance can be smaller than possible | [the chance is never below what the placements allow](../tests/research/test_random_entry.py) |
| the rivals trade on days on which the strategy could not trade yet | [days before the first possible trade are no days for the rivals either](../tests/research/test_random_entry.py) |
| returns and positions of different days are compared by their place | [two columns about different days are not compared](../tests/research/test_random_entry.py) |
| a short position is taken for no position | [unusable input is refused](../tests/research/test_random_entry.py) |
| two random trades can touch and become one | [a random placement keeps the trades as they are](../tests/research/test_random_entry.py) |
| the random trades always come in the same order | [every possible placement is equally likely](../tests/research/test_random_entry.py) |

## [research/evaluation.py](../src/signal_engine/research/evaluation.py)

| With this fault | this test fails |
| --- | --- |
| the best price of a day counts before the worst | [the worst price of a day counts before the best](../tests/research/test_evaluation.py) |
| there is no daily line | [the simulator knows the answer for a coin](../tests/research/test_evaluation.py) |
| the total line rises with the account | [the simulator knows the answer for a coin](../tests/research/test_evaluation.py) |
| the profit of the first step helps in the second | [the simulator knows the answer for a coin](../tests/research/test_evaluation.py) |
| attempts without an end are counted as lost | [an attempt without an end gives no result](../tests/research/test_evaluation.py) |
| the two steps may take a day longer than allowed | [the last day counts and the day after it does not](../tests/research/test_evaluation.py) |
| more attempts do not make the result more certain | [the summary of four attempts can be done in the head](../tests/research/test_evaluation.py) |
| the uncertainty leaves out that the history is short | [the summary of four attempts can be done in the head](../tests/research/test_evaluation.py) |
| the luck of a few attempts is counted as an error of the history | [the error from a short history is the one that the formula gives](../tests/research/test_evaluation.py) |
| two days are enough to see how wrong a history may be | [too few blocks cannot show how wrong the history may be](../tests/research/test_evaluation.py) |
| the days at both ends of the history come up less often | [a block is an unbroken piece and may begin on every day](../tests/research/test_evaluation.py) |
| the profit since the last payout is lost at the end | [the profit since the last payout is paid at the end](../tests/research/test_evaluation.py) |
| a contract that ends before its first payout is accepted | [a contract that makes no sense is refused](../tests/research/test_evaluation.py) |
| the fee is forgotten | [the simulator knows the answer for a coin](../tests/research/test_evaluation.py) |

## [research/coin_race.py](../src/signal_engine/research/coin_race.py)

| With this fault | this test fails |
| --- | --- |
| the way up and the way down are mixed up | [the formulas agree with the race worked out by hand](../tests/research/test_coin_race.py) |
| a loaded coin is treated like a fair one | [the formulas agree with the race worked out by hand](../tests/research/test_coin_race.py) |
| a funded account is paid only once | [a fair coin can be done in the head](../tests/research/test_coin_race.py) |
