# Security

## Report a weakness

Please do not open a public issue for it. Use the private form of GitHub:
[report a vulnerability](https://github.com/Ziyadahh/signal-engine/security/advisories/new).
Only the people who look after this repository can read it.

Write what you did, what happened, and what you expected. The smallest example that shows it
helps the most. There is no bounty, and no promise how soon you get an answer: this is a small
project. A weakness that is confirmed gets a fix, a planted fault that would bring it back, and
a line in the [changelog](CHANGELOG.md), with your name if you want that.

## What counts

There is no server behind this repository and no account with money. What counts is what can
happen to you when you build on the code:

- an order can leave twice, or before its claim is stored
- a strategy can trade although a stop is in force
- a secret gets into a log although the module about it says that it is hidden
- numbers of a broker pass that should be in doubt
- a stranger can change what the checks on GitHub run
- this repository shows a key, an address or a name that should not be public

For the first point the ledger expects two things of you, because it knows only what is in its file:

- Before a link to the ledger is made to lead somewhere else, stop every program that uses it, and
  move both files there: the ledger, and the one with the same name and `.sending` at the end.
  Otherwise one program can still use the old file while the next one uses the new file. Neither
  knows the orders of the other, and the same order can leave twice.
- Never put back an old copy of the ledger as it is, and never just take a bad line out. Each order
  that is missing would be sent again. If you have nothing else, note these orders in it before any
  program starts, under the same keys. [A sample](docs/samples.md#note-an-order-by-hand) shows how.

Every module says under "Limits" what it does not do. Those points are known. A better way is
still welcome, as an ordinary issue.

## Which version

A fix goes into the newest state of `main`, and from there into the next version. Older versions get
none. This project is not on PyPI: `pip install signal-engine` would give you another project's
package.
