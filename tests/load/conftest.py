"""Fixtures of the load tests: one crowd of users for the whole run."""

import time
import uuid

import pytest

from esload import USERS, Member, together

# lines for the summary at the end of the run
REPORT = []


@pytest.fixture(scope="session")
def crowd():
    run = uuid.uuid4().hex[:6]
    started = time.monotonic()
    members = together(lambda i, go: Member(i, f"load-{run}-{i:03d}@example.test"), range(USERS))
    together(lambda m, go: m.login(), members)
    REPORT.append(f"{USERS} accounts created and logged in to Roundcube in {time.monotonic() - started:.1f} s")
    yield members
    for m in members:
        m.close()


@pytest.fixture
def users(crowd):
    """The crowd, with nothing left over from the test before."""
    for m in crowd:
        m.forget()
        m.control()
    yield crowd
    for m in crowd:
        m.control()


@pytest.fixture
def report():
    return REPORT.append


def pytest_terminal_summary(terminalreporter):
    if REPORT:
        terminalreporter.section("load")
        for line in REPORT:
            terminalreporter.write_line(line)
