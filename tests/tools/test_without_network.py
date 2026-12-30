"""Is the network really gone for a program behind tools/without_network.sh?"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = str(Path(__file__).parents[2] / "tools" / "without_network.sh")
CONNECT = "import socket, sys; socket.create_connection(('127.0.0.1', int(sys.argv[1])), 5)"


def run(*command: str) -> subprocess.CompletedProcess[str]:
    """Run a command, and return its exit code and what it said."""
    return subprocess.run(command, capture_output=True, text=True, check=False)


@pytest.fixture(autouse=True)
def _the_system_can_do_it() -> None:
    attempt = run(SCRIPT, "true")
    if attempt.returncode:
        pytest.skip(f"this system does not let us cut off the network: {attempt.stderr}")


def test_a_program_finds_no_network() -> None:
    try:
        server = socket.create_server(("127.0.0.1", 0))
    except OSError:
        pytest.skip("the network is cut off already")
    with server:
        program = [sys.executable, "-c", CONNECT, str(server.getsockname()[1])]
        assert run(*program).returncode == 0
        assert run(SCRIPT, *program).returncode != 0


def test_the_rest_of_the_program_goes_on_as_usual() -> None:
    finished = run(SCRIPT, "sh", "-c", 'printf "%s|" "$@"; exit 7', "sh", "one word", "", "two")
    assert (finished.returncode, finished.stdout) == (7, "one word||two|")
