#!/bin/sh
# Run a command that cannot reach the network.
#
# The tests refuse to open a connection, but only inside their own process. Here the operating
# system refuses, and it does so for every program that a test starts as well.
#
# Run it: tools/without_network.sh python -m pytest
#
# On some systems (Ubuntu since 23.10) ordinary users may not do this. The error then comes from
# "unshare", nothing is run, and .github/workflows/checks.yml shows the setting that allows it.
set -eu

case "$(uname)" in
    Darwin) exec sandbox-exec -p '(version 1) (allow default) (deny network*)' "$@" ;;
    Linux) exec unshare --map-current-user --net -- "$@" ;;
    *) echo "this script knows macOS and Linux only" >&2 && exit 2 ;;
esac
