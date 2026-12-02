"""Starts the Temporal dev server, the flip server and the worker, runs the real client, and checks
what it prints. The flip server is random, so the checks are properties, not exact output.

Run with: poetry run pytest -m system
"""

import re
import sys
import math
import time
import random
import shutil
import signal
import socket
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from collections.abc import Iterator

import pytest

from exercise import config

pytestmark = pytest.mark.system

ROOT = Path(__file__).resolve().parent.parent
STARTED_LINE = re.compile(r"^Workflow flip-[0-9a-f-]{36} started$")
PROGRESS_LINE = re.compile(r"^(\d+) strings flipped, (\d+) HTTP OK received$")
NUM_OF_STRINGS = 25  # 3 batches; every round takes the flip server about 5 seconds


def address(host_and_port: str) -> tuple[str, int]:
    host, port = host_and_port.rsplit(":", 1)
    return host, int(port)


def url_address(url: str) -> tuple[str, int]:
    parsed = urlparse(url)
    assert parsed.hostname is not None and parsed.port is not None, f"No host or port in {url}"
    return parsed.hostname, parsed.port


TEMPORAL_ADDRESS = address(config.TEMPORAL_SERVER_ADDRESS)
FLIP_SERVER_ADDRESS = url_address(config.FLIP_SERVER_URL)


def is_listening(host_and_port: tuple[str, int]) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(host_and_port) == 0


def wait_until_listening(host_and_port: tuple[str, int], process: subprocess.Popen, name: str) -> None:
    deadline = time.monotonic() + 30
    while not is_listening(host_and_port):
        if process.poll() is not None:
            pytest.fail(f"{name} exited with code {process.returncode}")
        if time.monotonic() > deadline:
            pytest.fail(f"{name} did not start listening on {host_and_port}")
        time.sleep(0.2)


def stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@pytest.fixture(scope="module")
def system() -> Iterator[None]:
    for name, host_and_port in [("Temporal server", TEMPORAL_ADDRESS), ("flip server", FLIP_SERVER_ADDRESS)]:
        if is_listening(host_and_port):
            pytest.fail(f"Something is already listening on {host_and_port} ({name}); stop it first")
    temporal = shutil.which("temporal")
    if temporal is None:
        pytest.fail("The Temporal CLI ('temporal') is not installed")

    processes: list[subprocess.Popen] = []
    try:
        host, port = TEMPORAL_ADDRESS
        processes.append(subprocess.Popen(
            [temporal, "server", "start-dev", "--headless", "--ip", host, "--port", str(port),
             "--log-level", "error"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ))
        wait_until_listening(TEMPORAL_ADDRESS, processes[-1], "Temporal server")

        processes.append(subprocess.Popen(
            [sys.executable, "exercise/server.py"], cwd=ROOT,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ))
        wait_until_listening(FLIP_SERVER_ADDRESS, processes[-1], "flip server")

        worker = subprocess.Popen(
            [sys.executable, "-u", "-m", "exercise.worker"], cwd=ROOT,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        processes.append(worker)
        assert worker.stdout is not None  # Always set, since stdout=subprocess.PIPE
        first_line = worker.stdout.readline()
        if not first_line.startswith("Worker started"):
            pytest.fail(f"Worker did not start: {first_line}{worker.stdout.read()}")

        yield
    finally:
        for process in reversed(processes):
            stop(process)


def test_client_flips_all_strings_and_reports_consistent_progress(system):
    rng = random.Random(0)
    strings = ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=rng.randint(1, 8)))
               for _ in range(NUM_OF_STRINGS)]

    client = subprocess.run(
        [sys.executable, "-m", "exercise.client", *strings], cwd=ROOT,
        capture_output=True, text=True, timeout=180,
    )
    assert client.returncode == 0, client.stderr

    # stdout: every input string, flipped, in the original order
    assert client.stdout.split() == [string[::-1] for string in strings]

    # stderr: first the ID of the workflow that was started
    lines = client.stderr.splitlines()
    assert lines and STARTED_LINE.match(lines[0]), f"No 'started' line first on stderr: {lines[:1]}"

    # Then one progress line per update (a query that fails, e.g. before the workflow's
    # first task has run, is reported and skipped by the client)
    progress = []
    for line in lines[1:]:
        if line.startswith("Could not query progress"):
            continue
        match = PROGRESS_LINE.match(line)
        assert match, f"Unexpected line on stderr: {line!r}"
        progress.append((int(match[1]), int(match[2])))
    assert progress, "The client printed no progress"

    for (flipped, ok), (next_flipped, next_ok) in zip(progress, progress[1:]):
        assert next_flipped >= flipped and next_ok >= ok, f"Progress went backwards: {progress}"
    for flipped, ok in progress:
        assert flipped <= NUM_OF_STRINGS, f"More strings flipped than sent: {progress}"
        assert flipped <= 10 * ok, f"More strings flipped than 10 per HTTP OK: {progress}"

    final_flipped, final_ok = progress[-1]
    assert final_flipped == NUM_OF_STRINGS
    assert final_ok >= math.ceil(NUM_OF_STRINGS / 10)
