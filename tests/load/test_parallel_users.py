"""A hundred users at the same time (test cases 54 to 60).

Every user has an account of his own. The number of users is LOAD_USERS
(100 unless set). What is asserted:

- every edit is answered, and answered with success - except where edits
  meet that must not both go through: two of one account (one of them is
  told that another edit is running) and several of the very same message
  (case 59), and except the edits case 60 makes fail on purpose;
- afterwards the mail store holds exactly what it has to: every message
  once, with the subject of its last edit, body, other header lines, flags
  and INTERNALDATE as before, every neighbour flagged \\Deleted still there,
  nothing else. Read through an IMAP connection of the test, not through
  Roundcube. The store is looked at even when edits failed or were not
  answered - that is when a message could get lost -, so a failing run
  says both: which edits failed and whether every message is still there;
- no entry in Roundcube's error log, no temporary file and no lock file left
  (the checks of tests/conftest.py, after every test).

How many requests really ran at the same moment is not taken from the
client: the testkit plugin records start and end of every request on the
server, the tests count from that. Where it matters that all of them are in
the middle of the procedure together, a gate holds every request right
after its APPEND until all have arrived.
"""

import random
import re
import time
import uuid

import pytest

from eschecks import assert_same_message
from esimap import mutf7_encode
from esload import USERS, Background, Gate, Tracked, check_shared, peak, percentile, timeline, together
from esmail import load_fixture

SUBJECTS = (
    "Plain subject {n} of user {i}",
    "Größe und Maß, Nr. {n} für Nutzer {i}",
    "Emoji \U0001F4EC und ✓, {n}/{i}",
    "A long subject, " + "word " * 40 + "{n} of user {i}",
)


def failures(results):
    """The answers that are no success, shortened for a message."""
    return [(r["status"], r["code"], r["old_uid"]) for r in results if r["status"] != "ok"][:8]


def all_succeeded(results, check_store):
    """Every edit was answered with success, and the mail store holds what
    it has to. The store is checked first and in any case (see above)."""
    failed = sum(r["status"] != "ok" for r in results)
    try:
        check_store()
    except AssertionError as e:
        raise AssertionError(f"the check of the mail store failed: {e}"
                             + (f"; and {failed} of {len(results)} edits failed, e.g. {failures(results)}"
                                if failed else "")) from None
    assert not failed, (f"{failed} of {len(results)} edits failed, e.g. {failures(results)}; the mail store is "
                        f"complete: every message is there once, those of the failed edits unchanged")


def timing(seconds):
    return (f"median {percentile(seconds, 50):.2f} s, 95 % within {percentile(seconds, 95):.2f} s, "
            f"longest {max(seconds):.2f} s")


def subject(m, n):
    return SUBJECTS[(m.index + n) % len(SUBJECTS)].format(n=n + 1, i=m.index)


# -- test case 54 ---------------------------------------------------------------

def test_all_users_save_at_the_same_moment(users, report):
    """Every user has the dialog open; all of them save at the same moment.
    Three times, each time another message."""
    rounds = 3
    together(lambda m, go: m.seed("Load-Moment", rounds), users)
    since = time.time()
    results = []

    for n in range(rounds):
        def edit(m, go, n=n):
            msg = m.messages[n]
            shown = m.load(msg)
            go()
            return m.save(msg, subject(m, n), shown)

        results += together(edit, users)

    all_succeeded(results, lambda: together(lambda m, go: m.check(), users))
    seconds = [r["seconds"] for r in results]

    spans = timeline(users, since, action="plugin.edit_subject")
    assert len(spans) == USERS * rounds, "the server has seen every save request"
    # a wave that the web server works off one after the other proves nothing
    assert peak(spans) >= USERS * 0.8, f"only {peak(spans)} of {USERS} edits ran at the same moment on the server"
    report(f"case 54: {len(spans)} edits in {rounds} waves of {USERS}, all successful; "
           f"at most {peak(spans)} at the same moment on the server; {timing(seconds)}")


# -- test case 55 ---------------------------------------------------------------

def test_all_users_are_inside_the_procedure_at_once(users, report):
    """Every request is held right after it has stored its copy. Only when
    all of them are there - copy stored, original not yet removed, temporary
    file and lock in place - they go on together."""
    together(lambda m, go: m.seed("Load-Gate", 1), users)
    gate = Gate(users)
    since = time.time()
    running = Background(lambda m, go: m.save(m.messages[0], f"Held and released, user {m.index}",
                                              m.load(m.messages[0])), users)
    try:
        held = gate.wait_for(USERS, alive=running.alive)
        assert held == USERS, f"only {held} of {USERS} requests reached the middle of the procedure"

        # every mailbox holds the original, its copy and the neighbour
        assert together(lambda m, go: len(m.imap.uids("Load-Gate")), users) == [3] * USERS
    finally:
        gate.open()
        try:
            results = running.results()
        finally:
            gate.remove()

    all_succeeded(results, lambda: together(lambda m, go: m.check(), users))

    spans = timeline(users, since, event="gate")
    assert len(spans) == USERS
    assert peak(spans) == USERS, "all requests were held at the same moment"
    report(f"case 55: {USERS} edits held in the middle of the procedure at the same moment "
           f"(for {min(b for _, b in spans) - max(a for a, _ in spans):.1f} s), all successful after the release")


# -- test case 56 ---------------------------------------------------------------

def test_everyone_keeps_working(users, report):
    """Every user works on his own for a while: looks at the list, opens the
    dialog, saves; eight edits with pauses of different length, on four
    messages, so most messages are edited more than once."""
    edits = 8
    together(lambda m, go: m.seed("Load-Work", 4), users)
    since = time.time()

    def work(m, go):
        rnd = random.Random(m.index)
        results = []
        go()
        for n in range(edits):
            time.sleep(rnd.uniform(0, 0.4))
            msg = rnd.choice(m.messages)
            listed = m.rc.list_messages(mutf7_encode(msg.folder))
            assert listed.status_code == 200, (m.user, listed.status_code)
            results.append(m.save(msg, subject(m, rnd.randrange(1000)), m.load(msg)))
        return results

    started = time.monotonic()
    results = [r for per_user in together(work, users) for r in per_user]
    took = time.monotonic() - started
    all_succeeded(results, lambda: together(lambda m, go: m.check(), users))

    spans = timeline(users, since, action="plugin.edit_subject")
    assert len(spans) == USERS * edits
    report(f"case 56: {len(spans)} edits by {USERS} users in {took:.1f} s ({len(spans) / took:.0f} per second), "
           f"all successful; at most {peak(spans)} at the same moment on the server; "
           f"{timing([r['seconds'] for r in results])}")


# -- test case 57 ---------------------------------------------------------------

def test_several_tabs_per_user(users, report):
    """Every user saves three different messages at the same moment, as from
    three browser tabs. One edit per account at a time: while the first is
    in the middle of its procedure, the two others are refused with a
    message and change nothing. Tried again, they succeed."""
    tabs = 3
    together(lambda m, go: m.seed("Load-Tabs", tabs), users)
    pairs = [(m, n) for m in users for n in range(tabs)]
    shown = dict(zip([(m.index, n) for m, n in pairs],
                     together(lambda p, go: p[0].load(p[0].messages[p[1]]), pairs)))
    answered = []

    def edit(pair, go):
        m, n = pair
        go()
        result = m.save(m.messages[n], f"Tab {n + 1} of user {m.index}", shown[(m.index, n)])
        answered.append(1)
        return result

    gate = Gate(users)
    running = Background(edit, pairs)
    try:
        # one edit of every user holds the lock of its account ...
        held = gate.wait_for(USERS, alive=running.alive)
        assert held == USERS, f"an edit of only {held} of {USERS} users is under way"

        # ... and all the others have been answered meanwhile
        deadline = time.monotonic() + 180
        while len(answered) < len(pairs) - USERS and time.monotonic() < deadline:
            time.sleep(0.1)
        assert len(answered) == len(pairs) - USERS
        assert gate.waiting() == USERS, "no second edit of an account got as far as the first"
    finally:
        gate.open()
        try:
            results = running.results()
        finally:
            gate.remove()

    for m in users:
        mine = sorted((r["status"], r["code"]) for (o, _), r in zip(pairs, results) if o is m)
        assert mine == [("error", "errorbusy")] * (tabs - 1) + [("ok", None)], (m.user, mine)

    # the refused ones have changed nothing
    together(lambda m, go: m.check(), users)

    refused = [p for p, r in zip(pairs, results) if r["status"] != "ok"]
    retried = [r for per_user in together(
        lambda m, go: [m.save(m.messages[n], f"Tab {n + 1} of user {m.index}", shown[(m.index, n)])
                       for o, n in refused if o is m], users) for r in per_user]
    all_succeeded(retried, lambda: together(lambda m, go: m.check(), users))
    assert all(msg.edits == 1 for m in users for msg in m.messages)

    report(f"case 57: {len(pairs)} edits at the same moment, {tabs} per user: one per user went through, "
           f"{len(refused)} were told that another edit is running, changed nothing and succeeded when tried again")


# -- test case 58 ---------------------------------------------------------------

def test_users_share_a_folder(users, report):
    """All users work in one folder they share, each on messages of his own:
    first all save at the same moment, then all are held in the middle of
    the procedure at once. Every expunge has to hit exactly one UID."""
    folder = "Public/Shared-" + uuid.uuid4().hex[:8]
    owner = users[0]
    owner.imap.create(folder)
    owner.imap.select(folder)
    together(lambda m, go: m.seed(folder, 2, create=False), users)
    since = time.time()

    def edit(m, go):
        shown = m.load(m.messages[0])
        go()
        return m.save(m.messages[0], subject(m, 0), shown)

    results = together(edit, users)
    all_succeeded(results, lambda: check_shared(users, folder, owner.imap))
    seconds = [r["seconds"] for r in results]
    spans = timeline(users, since, action="plugin.edit_subject")

    gate = Gate(users)
    running = Background(lambda m, go: m.save(m.messages[1], subject(m, 1), m.load(m.messages[1])), users)
    try:
        held = gate.wait_for(USERS, alive=running.alive)
        assert held == USERS, f"only {held} of {USERS} requests reached the middle of the procedure"

        # two messages and a neighbour per user, and now a copy as well
        assert len(owner.imap.uids(folder)) == 4 * USERS
    finally:
        released = time.monotonic()
        gate.open()
        try:
            results = running.results()
        finally:
            gate.remove()
    rest = time.monotonic() - released

    all_succeeded(results, lambda: check_shared(users, folder, owner.imap))
    assert all(msg.edits == 1 for m in users for msg in m.messages)

    report(f"case 58: {USERS} users in one shared folder, each on his own messages: {USERS} edits at the same "
           f"moment (at most {peak(spans)} at once on the server; {timing(seconds)}), then {USERS} edits held "
           f"in the middle of the procedure together (all done {rest:.1f} s after the release); all successful, "
           f"{USERS} neighbours flagged \\Deleted kept")


# -- test case 59 ---------------------------------------------------------------

@pytest.mark.allow_errorlog(
    r"edit_subject: (the original UID \d+ in Public/\S+ was changed or removed during the edit"
    r"|UID \d+ in Public/\S+: fetched \d+ body bytes, expected \d+"
    r"|could not read the header of UID \d+ in Public/\S+)")
def test_all_users_edit_the_same_message(users, report):
    """All users have the dialog open for the very same message in a shared
    folder and save at the same moment, each with a subject of his own.

    The first edit that replaces the original stands; the others find the
    message gone or changed and take their copy back. The message is never
    lost. Where two edits remove the original within the same milliseconds,
    two versions remain and both users are told that their edit succeeded
    (README, "Gleichzeitige Bearbeitung"); such a second version may carry
    the \\Deleted flag the first edit had just put on the original. One
    version without it always remains.
    """
    rounds = 5
    folder = "Public/Same-" + uuid.uuid4().hex[:8]
    owner = users[0]
    owner.imap.create(folder)
    owner.imap.select(folder)
    answers = {}
    doubles = flagged = 0

    for n in range(rounds):
        uid = owner.imap.append(folder, b"X-Load-Id: same-%d\r\n" % n + load_fixture("attachments.eml"),
                                flags=[r"\Seen", "$label1"])
        before = owner.imap.snapshot(folder, uid)
        neighbour = owner.imap.append(folder, b"X-Load-Id: neighbour-%d\r\n" % n + load_fixture("simple.eml"),
                                      flags=[r"\Deleted", r"\Seen"])
        neighbour_before = owner.imap.snapshot(folder, neighbour)
        others = set(owner.imap.uids(folder)) - {uid}

        def edit(m, go):
            msg = Tracked(folder, uid, before)
            shown = m.load(msg)
            go()
            return m.save(msg, f"Round {n + 1}, user {m.index}", shown)

        results = together(edit, users)

        for r in results:
            answers[(r["status"], r["code"])] = answers.get((r["status"], r["code"]), 0) + 1
        other = [r for r in results if r["status"] != "ok" and (r["status"], r["code"]) not in (
            ("error", "errornotfound"), ("error", "errorchanged"), ("error", "errorfetch"))]

        won = sorted(f"Round {n + 1}, user {m.index}" for m, r in zip(users, results) if r["status"] == "ok")
        versions = [owner.imap.snapshot(folder, u) for u in sorted(set(owner.imap.uids(folder)) - others)]

        # never lost - looked at first, whatever the answers were -, and what
        # the users were told is what is there
        assert versions, f"the message is gone; answers: {failures(results)}"
        assert not other, f"answers that must not occur: {failures(other)}; the message is still there"
        assert sorted(v.subjects()[0] for v in versions) == won
        for v in versions:
            assert v.body_sha256 == before.body_sha256
            assert v.fields_without("subject") == before.fields_without("subject")
            assert v.internaldate == before.internaldate
            assert v.flags in (before.flags, before.flags | {r"\Deleted"}), v.flags
        assert any(v.flags == before.flags for v in versions), "no version without \\Deleted is left"
        assert_same_message(neighbour_before, owner.imap.snapshot(folder, neighbour))
        doubles += len(versions) > 1
        flagged += any(v.flags != before.flags for v in versions)

    report(f"case 59: {rounds} times {USERS} users saved the very same message at the same moment: never lost; "
           f"{rounds - doubles} times one version remained, {doubles} times two ({flagged} times one of them "
           f"flagged \\Deleted); answers: "
           + ", ".join(f"{count} x {code or status}" for (status, code), count in sorted(
               answers.items(), key=lambda a: -a[1])))


# -- test case 60 ---------------------------------------------------------------

@pytest.mark.expect_errorlog(r"edit_subject: verification of the copy UID \d+ in Public/Faults-\w+ failed: size \d+ instead of \d+")
def test_failed_edits_among_the_others(users, report, errorlog):
    """Edits that fail in the middle of the crowd, in one shared folder.

    For every fourth user the copy arrives damaged on the server (the
    testkit plugin adds a byte to it before the APPEND). All requests are
    held right after the APPEND and go on together: three of four replace
    their message, every fourth finds its copy wrong, takes it back and
    keeps the original. Replacing and taking back each remove exactly one
    UID, all of them in the same folder at the same time.
    """
    folder = "Public/Faults-" + uuid.uuid4().hex[:8]
    owner = users[0]
    owner.imap.create(folder)
    owner.imap.select(folder)
    together(lambda m, go: m.seed(folder, 1, create=False), users)
    unlucky = {m.index for m in users if m.index % 4 == 0}
    together(lambda m, go: m.session("rc-sim"), [m for m in users if m.index in unlucky])
    since = time.time()

    def edit(m, go):
        msg = m.messages[0]
        return m.save(msg, subject(m, 0), m.load(msg), host="rc-sim" if m.index in unlucky else None)

    gate = Gate(users)
    for m in users:
        if m.index in unlucky:
            m.control(wait_at_gate=gate.name, corrupt_append=True)
    running = Background(edit, users)
    try:
        held = gate.wait_for(USERS, alive=running.alive)
        assert held == USERS, f"only {held} of {USERS} requests reached the middle of the procedure"

        # a message and a neighbour per user, and now a copy as well
        assert len(owner.imap.uids(folder)) == 3 * USERS
    finally:
        gate.open()
        try:
            results = running.results()
        finally:
            gate.remove()

    # the mail store first: every message once, those of the failed edits as
    # they were, no copy left
    check_shared(users, folder, owner.imap)
    for m, r in zip(users, results):
        expected = ("error", "errorverify") if m.index in unlucky else ("ok", None)
        assert (r["status"], r["code"]) == expected, (m.user, r)
    assert [m.messages[0].edits for m in users] == [0 if m.index in unlucky else 1 for m in users]
    assert len(re.findall(r"edit_subject: verification of the copy UID \d+ in Public/", errorlog.new())) == len(unlucky)

    spans = timeline(users, since, event="gate")
    assert peak(spans) == USERS, "all requests were held at the same moment"
    report(f"case 60: {USERS} users in one shared folder, all held in the middle of the procedure together: "
           f"the {len(unlucky)} edits whose copy arrived damaged were refused, took their copy back and left "
           f"their message as it was; the other {USERS - len(unlucky)} succeeded")
