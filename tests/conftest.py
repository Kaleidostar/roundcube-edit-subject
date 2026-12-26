"""Shared fixtures for the integration and browser tests.

Every test gets its own IMAP account (Dovecot accepts any user name with
the test password), so tests never see each other's messages.
"""

import json
import re
import uuid

import pytest

from esenv import CTL_DIR, LOG_DIR, MESSAGES_CACHE, PASSWORD, TEMP_DIR
from esimap import Imap
from esmail import load_fixture
from esrc import Roundcube


def new_account(request, prefix=""):
    name = re.sub(r"[^a-z0-9]+", "-", request.node.name.lower()).strip("-")[:28]
    return f"{prefix}{name}-{uuid.uuid4().hex[:8]}@example.test"


class Env:
    """Account plus helpers bound to one test."""

    def __init__(self, request):
        self.request = request
        self.user = new_account(request)
        self._imap = {}
        self._rc = {}
        self._folders = {}

    def imap(self, server="dovecot"):
        if server not in self._imap:
            self._imap[server] = Imap(server, 31143, self.user, PASSWORD)
        return self._imap[server]

    def rc(self, host="rc", language="en-US"):
        key = (host, language)
        if key not in self._rc:
            self._rc[key] = Roundcube(host, self.user, PASSWORD, language)
        return self._rc[key]

    def seed(self, raw, folder="INBOX", flags=(), date=None, server="dovecot"):
        """APPEND a message (bytes or fixture name) and return its UID."""
        if isinstance(raw, str):
            raw = load_fixture(raw)
        imap = self.imap(server)
        if folder != "INBOX" and folder not in self._folders.setdefault(server, set()):
            imap.create(folder)
            self._folders[server].add(folder)
        uid = imap.append(folder, raw, flags=flags, date=date)
        # Dovecot 2.4.5 corrects the UIDVALIDITY of a new folder when it is
        # opened for the first time after that. Another connection can count
        # 0 messages at this moment (STATUS: 3 of 400 times), and Roundcube
        # then shows an empty list. So it happens here.
        imap.select(folder)
        return uid

    def control(self, **settings):
        """Write the control file read by the edit_subject_testkit plugin."""
        name = re.sub(r"[^a-z0-9@._-]", "_", self.user, flags=re.I)
        (CTL_DIR / f"{name}.json").write_text(json.dumps(settings))

    def observed(self):
        name = re.sub(r"[^a-z0-9@._-]", "_", self.user, flags=re.I)
        f = CTL_DIR / f"{name}.observed.json"
        return json.loads(f.read_text()) if f.exists() else []

    def close(self):
        for c in self._imap.values():
            c.close()


@pytest.fixture
def env(request):
    e = Env(request)
    yield e
    e.close()


# -- checks that apply to every test ------------------------------------------

def errorlog_size():
    f = LOG_DIR / "errors.log"
    return f.stat().st_size if f.exists() else 0


def errorlog_since(offset):
    f = LOG_DIR / "errors.log"
    if not f.exists():
        return ""
    with f.open("rb") as fh:
        fh.seek(offset)
        return fh.read().decode("utf-8", "replace")


# Roundcube's own race, nothing of the plugin (seen with 1.7.6, SQLite and
# messages_cache on 29.11.2026, once in 34 runs of the test that opens the
# edited message). The page of a message that is not cached yet and the
# requests this page sends itself (attachment thumbnail, page navigation)
# all store the cache row when they end. rcube_db::insert_or_update() is an
# UPDATE followed by an INSERT for SQLite; of two requests that find no row
# the second fails with this entry. The row is there, nothing else follows.
CACHE_RACE = re.compile(r'DB Error: \[19\] UNIQUE constraint failed: cache_messages\.user_id, '
                        r'cache_messages\.mailbox, cache_messages\.uid \(SQL Query: INSERT INTO "cache_messages" ')


def without_cache_race(text):
    """Error log text without the entries of Roundcube's cache race."""
    if not MESSAGES_CACHE:
        return text
    return "".join(l for l in text.splitlines(keepends=True) if not CACHE_RACE.search(l))


def plugin_temp_files():
    return sorted(p.name for p in TEMP_DIR.iterdir() if "edit_subject" in p.name) if TEMP_DIR.exists() else []


@pytest.fixture
def errorlog():
    """Access to the Roundcube error log lines written during the test."""

    class Log:
        def __init__(self):
            self.offset = errorlog_size()

        def new(self):
            return errorlog_since(self.offset)

    return Log()


_blamed_files = set()  # temp files a test has already failed for


@pytest.fixture(autouse=True)
def _global_checks(request):
    """No error log entries and no plugin temp files after any test.

    Tests that expect a logged error declare it with
    @pytest.mark.expect_errorlog("regex"). Where the outcome of a race
    decides whether an entry is written, @pytest.mark.allow_errorlog("regex")
    lets it pass without asking for it.
    """
    offset = errorlog_size()
    yield
    # the runner cannot remove them: one failed test must not fail all others
    leftovers = [name for name in plugin_temp_files() if name not in _blamed_files]
    _blamed_files.update(leftovers)
    assert not leftovers, f"temp files left behind: {leftovers}"
    new = without_cache_race(errorlog_since(offset))
    allowed = [p for mark in request.node.iter_markers("allow_errorlog") for p in mark.args]
    if allowed:
        new = "".join(l for l in new.splitlines(keepends=True) if not any(re.search(p, l) for p in allowed))
    marker = request.node.get_closest_marker("expect_errorlog")
    if marker is None:
        assert new == "", f"unexpected Roundcube error log entries:\n{new}"
    else:
        patterns = marker.args
        for pattern in patterns:
            assert re.search(pattern, new), f"expected error log entry /{pattern}/, got:\n{new}"
        unrelated = [l for l in new.splitlines() if l.strip()
                     and not any(re.search(pattern, l) for pattern in patterns)
                     and not l.startswith((" ", "\t", "#", "Stack trace", "PHP Stack"))]
        assert not unrelated, "unexpected additional Roundcube error log entries:\n" + "\n".join(unrelated)


def pytest_configure(config):
    config.addinivalue_line("markers", "expect_errorlog(pattern): test expects matching error log entries")
    config.addinivalue_line("markers", "allow_errorlog(pattern): matching error log entries may occur")
