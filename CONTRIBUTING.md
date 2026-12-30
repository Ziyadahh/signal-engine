# Contributing

The most useful thing you can send is a fault that no test notices. After that: a case in which a
module goes on although it should stop, and a limit that a module does not mention.

## Set up

With [uv](https://docs.astral.sh/uv/), which installs the exact versions of the lock file:

```sh
uv sync --locked --extra dev --extra fast
. .venv/bin/activate
```

With pip:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev,fast]"
```

`fast` stands for numba. Everything works without it, only slower.

## Run the checks

| Command | What it does |
| --- | --- |
| `make check` | Style, types and all tests. Every change has to pass this |
| `make offline` | All tests again, while the operating system cuts off the network |
| `make faults` | Breaks the package on purpose, once for every fault in the table, and names the test that noticed. It takes minutes |
| `make format` | Repairs the style |

GitHub runs the same commands on Linux and macOS, with Python 3.11 to 3.14, without numba, and
with the oldest versions that are allowed. Python 3.15 runs there as well, and may fail until it
has passed once.

If you use [pre-commit](https://pre-commit.com), run `pre-commit install` once. From then on the
quick checks run before every commit, together with a search for passwords and keys in what you
are about to commit.

## A test has to be red once

A test that was never red may be testing nothing. So before you send a change, put the mistake
that it prevents into the code, and see which test fails. The pull request asks for both.

If the mistake breaks something that a module promises, it belongs in
[faults.toml](tests/planted_faults/faults.toml): a text that is in the source exactly once, what
could stand there by mistake, and what would go wrong then. `make faults` writes
[docs/planted_faults.md](docs/planted_faults.md) again. Every module has at least one.

## What fits in here

- Small modules that say in their first lines which problem they solve, which failure taught it,
  and what they do not do.
- Code that stops when it cannot know, and says why.
- Nothing that opens a connection. The caller hands over a function that does. The reasons for
  this and for other choices are in [docs/decisions](docs/decisions/README.md).
- numpy and pandas, and no other package at run time.
- No strategy: no rules for buying and selling, no settings, no results.
- Made-up numbers and names in examples and tests. Please send no keys, no account numbers, and
  no prices that you may not share.

## Who wrote it, and who answers for it

The code was written with the help of AI coding assistants. It is checked by tests and by planted
faults. Other AI sessions, which had not written it, read the code and tried to break it. You may
use such tools, too. If you send a change, you have read every line of it and can say why it is
there.

What you send is published under the [licence](LICENSE) of this repository.
