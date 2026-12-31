# 1. The claim is on disk before the order leaves

## Problem

A program that dies between sending an order and noting it down does not know what it did. When
it starts again it sends the order once more, and the position is twice as big as planned. Two
copies of the program on one machine, one started by hand and one by a schedule, do the same
harm.

## Choice

`send_once` writes a claim into an append-only file before the order leaves. Asking "was this
order claimed?" and writing the claim are one step under one lock, and the line is flushed with
the strongest flush the system offers. A key can be claimed once, ever, whatever became of the
order.

After a crash the open claim never means "send again". It raises `AskTheBrokerError`, and it
goes on raising it for every order until you have asked the broker and noted the answer with
evidence. Nothing in this package tries again by itself.

An open claim can also belong to a program that is still sending. From here the two look the
same, and "the broker does not know this order" would be wrong a moment later. So a program
holds a second lock from the claim to its answer. While its send runs, no other program can note
an answer for it or make a claim of its own.

Without an answer the program does not give this lock back, it only closes the file. So a child
process that a failed send made by `fork` and left behind keeps the lock, also when the caller
has caught the error, and its own program has to wait for it like all others. Inside of a block of
`sending()` nothing waits, so `send_once` refuses to run in one. A thread, a worker process that
was there before the claim, or a process that was started in another way is not seen. So a `send`
that gives up has to stop everything that it started.

That lock is on an empty file next to the ledger. It looks like a leftover of a crash, so it may
get deleted while a program is sending, and a new one would know nothing about that program. So
the ledger never makes a new one by itself. It stops, and says what to look for.

`may_send` is asked between the claim and the send, because a stop can come at any moment. An
order that is held back there is noted as not sent.

Both parts are old ideas. A database notes a change in its
[write-ahead log](https://www.postgresql.org/docs/current/wal-intro.html), and stores that note,
before it touches the data. A payment service knows a repeated request by its
[idempotency key](https://docs.stripe.com/api/idempotent_requests) and gives the first answer
again. A broker may not offer that, so here a second request is not sent at all.

## Cost

- One lost reply blocks the whole account until a person, or a program that knows this broker,
  has looked.
- A `send` that hangs blocks the other programs as well, so it needs a time limit of its own.
- What `send` does inside cannot be seen from here. Some libraries try again by themselves after
  an error, and then one claim stands for two orders. That has to be turned off.
- Two flushes for each order. This is made for a handful of orders a day, not for thousands.
- One ledger, one account, one machine. A second machine has its own ledger and knows nothing
  about this one, and a network drive may ignore the locks. A new ledger needs a drive with hard
  links, which exFAT for example does not have.
- Before a link to the ledger leads somewhere else, every program has to be stopped, and both
  files have to move there. A program that still runs keeps to the file that it found first, and
  stops when it sees the change, but in the middle of an order only after the order has left. A
  program that starts in between finds no claim, and nothing here can keep it from sending again.
- An old copy of the ledger lacks the newest orders, and a damaged one lacks each line that is taken
  out to repair it. When nothing else is left, a person has to [note these orders in
  it](../samples.md#note-an-order-by-hand), under the same keys, before any program starts. Only a
  program that still runs notices what is missing, because it remembers which orders it has seen.
- The ledger knows which orders left, not which were filled.

## What would change our mind

A broker that refuses a second order with the same key for every kind of order, and that can be
asked for an order by this key. Then a program could answer the open claim itself. Some brokers
refuse a second order with the same id, others do not, so today the claim stays on our side.

## Where to see it

[`orders/ledger.py`](../../src/signal_engine/orders/ledger.py),
[`orders/submit.py`](../../src/signal_engine/orders/submit.py),
[`tests/orders/test_processes.py`](../../tests/orders/test_processes.py) (real processes, killed
before and after the order left, or with a link that changes while they run), and
[`examples/crash_between_claim_and_send.py`](../../examples/crash_between_claim_and_send.py).
