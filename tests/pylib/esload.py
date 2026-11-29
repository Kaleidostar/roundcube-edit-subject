"""Many users at once: helpers for the load tests (tests/load).

Every simulated user ("member") has an account of its own, a Roundcube
session and an IMAP connection for the checks. What the tests assert about
the mail store is read through these IMAP connections, never through
Roundcube.
"""

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from eschecks import assert_replaced, assert_same_message
from esenv import CTL_DIR, PASSWORD
from esimap import Imap, mutf7_encode
from esmail import load_fixture
from esrc import Roundcube

USERS = int(os.environ.get("LOAD_USERS", "100"))
DATE_2019 = datetime(2019, 3, 5, 14, 22, 1, tzinfo=timezone(timedelta(hours=1)))

# what the seeded messages look like, in turn
KINDS = ("simple.eml", "attachments.eml", "subject-folded-encoded.eml", "signed.eml")
FLAGS = ((r"\Seen",), (r"\Seen", r"\Flagged", "$label1"), (), (r"\Answered", "$Forwarded"))


def ctl_name(user):
    """File name the testkit plugin uses for a user."""
    return re.sub(r"[^a-z0-9@._-]", "_", user, flags=re.I)


def together(fn, items, timeout=600):
    """Call fn(item, go) for every item, each in a thread of its own.

    go() makes a thread wait until all of them have called it, then all go
    on at the same moment; a function that never calls it is not held back.
    Returns the results in the order of the items. An exception in any
    thread fails the caller, with all of them in the message.
    """
    items = list(items)
    results = [None] * len(items)
    errors = {}
    barrier = threading.Barrier(len(items)) if items else None

    def work(i, item):
        called = []

        def go():
            called.append(1)
            barrier.wait(timeout=timeout)

        try:
            results[i] = fn(item, go)
        except Exception as e:  # noqa: BLE001 - reported below
            errors[i] = f"{type(e).__name__}: {str(e)[:300]}"
            if not called:
                # the others must not wait for this one
                barrier.abort()

    threads = [threading.Thread(target=work, args=(i, item), daemon=True) for i, item in enumerate(items)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
    alive = sum(t.is_alive() for t in threads)
    assert not alive, f"{alive} of {len(threads)} threads did not end within {timeout} s"
    assert not errors, f"{len(errors)} of {len(items)} failed, e.g. " + "; ".join(
        f"#{i}: {e}" for i, e in sorted(errors.items())[:5])
    return results


class Background:
    """together() in a thread of its own, so that the test can act meanwhile."""

    def __init__(self, fn, items):
        self._out = {}

        def run():
            try:
                self._out["results"] = together(fn, items)
            except BaseException as e:  # noqa: BLE001 - passed on by results()
                self._out["error"] = e

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def alive(self):
        return self._thread.is_alive()

    def results(self, timeout=600):
        self._thread.join(timeout)
        assert not self._thread.is_alive(), f"not done within {timeout} s"
        if "error" in self._out:
            raise self._out["error"]
        return self._out["results"]


class Gate:
    """Holds every edit of some users right after its APPEND - copy stored,
    original not yet removed - until the gate is opened (testkit option
    wait_at_gate)."""

    def __init__(self, members):
        self.name = "gate-" + uuid.uuid4().hex[:8]
        self.members = list(members)
        self._open = CTL_DIR / f"{self.name}.open"
        for m in self.members:
            m.control(wait_at_gate=self.name)

    def waiting(self):
        return len(list(CTL_DIR.glob(f"*.waiting.{self.name}")))

    def wait_for(self, count, alive=None, timeout=180):
        """Wait until that many requests are held; returns how many are."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and (alive is None or alive()):
            if self.waiting() >= count:
                break
            time.sleep(0.1)
        return self.waiting()

    def open(self):
        self._open.touch()

    def remove(self):
        """Only when no request waits any more."""
        for m in self.members:
            m.control()
        if self._open.exists():
            self._open.unlink()


class Tracked:
    """A message of a test: where it is now and what it has to look like."""

    def __init__(self, folder, uid, before):
        self.folder = folder
        self.uid = uid
        self.before = before
        self.subject = (before.subjects() or [""])[0]
        self.edits = 0

    def edited(self, data, subject):
        self.uid = data["uid"]
        self.subject = subject
        self.edits += 1


class Member:
    """One simulated user."""

    def __init__(self, index, user, server="dovecot"):
        self.index = index
        self.user = user
        self.imap = Imap(server, 31143, user, PASSWORD)
        self.rc = None
        self._sessions = {}
        self.messages = []
        self.neighbours = []

    def login(self, host="rc"):
        self.rc = self.session(host)

    def session(self, host):
        """The Roundcube session of this user under a host name; every name
        selects a scenario of the test configuration ("rc-sim": the storage
        driver of the testkit plugin, which can make an edit fail)."""
        if host not in self._sessions:
            self._sessions[host] = Roundcube(host, self.user, PASSWORD, keepalive=False)
        return self._sessions[host]

    def control(self, **settings):
        """Write the control file the testkit plugin reads for this user."""
        f = CTL_DIR / (ctl_name(self.user) + ".json")
        if settings:
            f.write_text(json.dumps(settings))
        elif f.exists():
            f.unlink()

    def seed(self, folder, count, neighbours=1, create=True):
        """Put messages of different kinds into a folder and remember them.

        The neighbours are flagged \\Deleted: an expunge that is not limited
        to one UID would take them along.
        """
        if create and folder != "INBOX":
            self.imap.create(folder)
        seeded = []
        for n in range(count):
            raw = b"X-Load-Id: %d-%d\r\n" % (self.index, n) + load_fixture(KINDS[(self.index + n) % len(KINDS)])
            uid = self.imap.append(folder, raw, flags=FLAGS[(self.index + n) % len(FLAGS)],
                                   date=DATE_2019 if n % 2 else None)
            seeded.append(Tracked(folder, uid, self.imap.snapshot(folder, uid)))
        for n in range(neighbours):
            uid = self.imap.append(folder, b"X-Load-Id: %d-n%d\r\n" % (self.index, n) + load_fixture("simple.eml"),
                                   flags=[r"\Deleted", r"\Seen"])
            self.neighbours.append(Tracked(folder, uid, self.imap.snapshot(folder, uid)))
        self.messages += seeded
        return seeded

    def load(self, msg):
        """Ask for the subject like the dialog does when it opens."""
        loaded = self.rc.load_subject(msg.uid, mutf7_encode(msg.folder)).callback("plugin.edit_subject_loaded")
        assert loaded["status"] == "ok", (self.user, msg.uid, loaded)
        return loaded["subject"]

    def save(self, msg, subject, expected, host=None):
        """Save like the dialog does. Returns the result data, with the time
        the request took and its HTTP status.

        A request without a usable answer (connection lost, HTTP 500, no
        result in the response) is a result as well, with the status
        "unanswered": the test goes on to look at the mail store - what such
        a request left there is what matters most.
        """
        started = time.monotonic()
        try:
            rc = self.session(host) if host else self.rc
            r = rc.edit_subject(msg.uid, mutf7_encode(msg.folder), subject, expected=expected)
            data = r.callback("plugin.edit_subject_done")
            data["http"] = r.status_code
        except Exception as e:  # noqa: BLE001 - reported as a result
            data = {"status": "unanswered", "code": f"{type(e).__name__}: {str(e)[:200]}",
                    "old_uid": msg.uid, "http": None}
        data["seconds"] = time.monotonic() - started
        if data["status"] == "ok":
            msg.edited(data, subject)
        return data

    def check(self):
        """The mail store holds exactly what it has to: every message of the
        test once, edited as recorded, every neighbour untouched, nothing else."""
        folders = {}
        for m in self.messages + self.neighbours:
            folders.setdefault(m.folder, []).append(m)
        for folder, msgs in folders.items():
            assert_uids(self.imap.uids(folder), msgs, f"{self.user}, {folder}")
        for m in self.messages:
            now = self.imap.snapshot(m.folder, m.uid)
            if m.edits:
                assert_replaced(m.before, now, m.subject)
            else:
                assert_same_message(m.before, now)
        for m in self.neighbours:
            assert_same_message(m.before, self.imap.snapshot(m.folder, m.uid))

    def forget(self):
        self.messages = []
        self.neighbours = []

    def close(self):
        self.control()
        self.imap.close()


def assert_uids(found, tracked, where):
    """A folder holds exactly the messages of the test. A missing UID is a
    lost message, one that is not expected a copy that was left behind."""
    have, want = set(found), {m.uid for m in tracked}
    assert have == want, (f"{where}: missing UIDs {sorted(want - have)[:20]}, "
                          f"not expected {sorted(have - want)[:20]}")


def check_shared(members, folder, imap):
    """A folder all members work in holds exactly what it has to: every
    message of every member once, edited as recorded, every neighbour
    untouched, nothing else."""
    tracked = [m for member in members for m in member.messages + member.neighbours if m.folder == folder]
    assert_uids(imap.uids(folder), tracked, folder)
    for member in members:
        for m in member.messages:
            now = imap.snapshot(folder, m.uid)
            if m.edits:
                assert_replaced(m.before, now, m.subject)
            else:
                assert_same_message(m.before, now)
        for m in member.neighbours:
            assert_same_message(m.before, imap.snapshot(folder, m.uid))


def timeline(members, since, event="request", action=None):
    """What the testkit plugin recorded for these users since a moment
    (seconds since the epoch): one [start, end] per request or gate."""
    spans = []
    for m in members:
        f = CTL_DIR / (ctl_name(m.user) + ".timeline.jsonl")
        if not f.exists():
            continue
        for line in f.read_text().splitlines():
            e = json.loads(line)
            if e["event"] == event and e["start"] >= since and (action is None or e.get("action") == action):
                spans.append((e["start"], e["end"]))
    return spans


def peak(spans):
    """Largest number of spans that were open at the same moment."""
    # an end before a start at the same instant: the two do not overlap
    events = sorted([(a, 1) for a, _ in spans] + [(b, -1) for _, b in spans], key=lambda e: (e[0], e[1]))
    now = most = 0
    for _, step in events:
        now += step
        most = max(most, now)
    return most


def percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p / 100))] if values else 0.0
