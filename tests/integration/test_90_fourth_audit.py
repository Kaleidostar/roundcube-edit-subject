"""Fourth audit (test cases 63, 66 to 69 and 71): what the audit of 25.12.2026 found.

- Case 63: Dovecot may still show a message another client has removed and
  name the removal in the same answer. The plugin read the first part only:
  it deleted the original although the copy was gone (no version was left),
  or reported success although the original was gone (it came back). In a
  folder many users work in every answer names a removal, but of others.
- Case 66: with a size that is too small in the name of a message file
  Dovecot ends the body early and says nothing. The plugin stored the short
  message and deleted the complete one. What prevents this now must not
  refuse messages that are unusual, but complete, and not hang when a message
  file is damaged.
- Case 67: a body that stops early ends the use of the connection. A message
  another client has removed meanwhile must not be taken for that.
- Case 68: a fatal error of PHP in Roundcube 1.6 and 1.7 left the temporary
  file with the message behind.
- Case 69: options in the plugin's own file win over the main configuration.
- Case 71: with use_secure_urls only the plugin compares the request token,
  and _uid and _mbox may arrive as lists. The tests stayed green when the
  comparison and the check for lists were taken out.

The order of events is always the same. The state on the server is read
through an independent IMAP connection, as everywhere.
"""

import re

import pytest

from eschecks import assert_replaced, assert_same_message, done
from esenv import PASSWORD, TEMP_DIR, VMAIL_DIR, rc_major_minor
from esimap import Imap
from esmail import load_fixture
from esrc import Roundcube

SENDER = b"From: a@example.test\r\nMessage-ID: <x@example.test>\r\n"
LETTER = b"Subject: Old\r\n" + SENDER + b"\r\n" + b"".join(b"Line %d of the letter\r\n" % n for n in range(1, 101))


# -- test case 66: the size in the name of the message file is too small -----------

def message_file(user):
    """The file of the only message of an account on the Dovecot server."""
    [path] = [p for p in (VMAIL_DIR / user).rglob("*,W=*") if p.is_file()]
    return path


@pytest.mark.parametrize("raw", [LETTER, load_fixture("attachments.eml")], ids=["plain text", "multipart"])
@pytest.mark.expect_errorlog(r"edit_subject: UID \d+ in INBOX: fetched \d+ body bytes, expected \d+")
def test_message_longer_than_its_file_name_says_is_not_cut_off(env, raw):
    """Dovecot takes the size of a message from the name of its Maildir file
    (",W=n"). With 200 bytes too few there it announced that size, sent a body
    of just that length, and the edit "succeeded" without the last 200 bytes."""
    imap = env.imap()
    env.seed(raw, flags=[r"\Seen"])
    file = message_file(env.user)
    size = f",W={len(raw)}"
    assert size in file.name
    file = file.rename(file.with_name(file.name.replace(size, f",W={len(raw) - 200}")))
    # To Dovecot the renamed file is a new message. With the cache gone as
    # well, nothing is known about its real size.
    (file.parent.parent / "dovecot.index.cache").unlink(missing_ok=True)
    content = file.read_bytes()
    # Only the UID, the message must not be opened before the edit: once
    # Dovecot has read the MIME parts it sends all of the body, and that was
    # noticed before, too.
    [uid] = imap.uids("INBOX")

    r = env.rc().edit_subject(uid, "INBOX", "Cut off")
    result = done(r)

    assert result["status"] == "error" and result["code"] == "errorfetch", result
    assert ("The message could not be read completely. It is unchanged.", "error") in r.messages()
    assert message_file(env.user) == file, "still the only message, with the same flags"
    assert file.read_bytes() == content


@pytest.mark.parametrize("raw", [LETTER, load_fixture("attachments.eml")], ids=["plain text", "multipart"])
@pytest.mark.expect_errorlog(r"edit_subject: UID \d+ in INBOX: "
                             r"(fetched \d+ body bytes, expected \d+|the server did not send the message)")
def test_message_file_cut_off_behind_its_header(env, raw):
    """Dovecot remembers the MIME parts of a message it has shown before. If
    the file has lost its body since, it announces one byte of the first part,
    cannot send it and closes the connection. Roundcube's execute() waits for
    such a byte in an endless loop, until PHP ends the request (after 120
    seconds here): the plugin must not ask with it. What handlePartBody() of
    Roundcube 1.4 returns, and with it the entry in the log, depends on
    whether the connection is closed yet when it looks for the byte."""
    imap = env.imap()
    uid = env.seed(raw, flags=[r"\Seen"])
    file = message_file(env.user)
    imap.select("INBOX")
    for _ in range(2):
        assert imap.conn.uid("FETCH", str(uid), "(BODYSTRUCTURE)")[0] == "OK"
    imap.conn.close()
    header = file.read_bytes().partition(b"\n\n")[0] + b"\n\n"  # stored with LF
    with file.open("r+b") as f:
        f.truncate(len(header))
    assert b"Subject: " in header and file.read_bytes() == header

    r = env.rc().edit_subject(uid, "INBOX", "Cut off")

    assert r.status_code == 200, f"HTTP {r.status_code} after {r.http.elapsed}"
    result = done(r)
    assert result["status"] == "error" and result["code"] == "errorfetch", result
    assert ("The message could not be read completely. It is unchanged.", "error") in r.messages()
    [left] = [p for p in (VMAIL_DIR / env.user).rglob("*") if p.is_file() and p.parent.name in ("cur", "new")]
    assert left.read_bytes() == header, "still the only message"


@pytest.mark.parametrize("raw", [
    pytest.param(b"Subject: Old\r\n" + SENDER + b"\r\nx", id="body of one byte"),
    pytest.param(b"Subject: Old\r\n" + SENDER + b"\r\n", id="empty body"),
    pytest.param(b"Subject: Old\r\n" + SENDER, id="no empty line"),
    pytest.param(b"\r\nText\r\n", id="empty header"),
    pytest.param(b"\r\n", id="only an empty line"),
])
def test_unusual_but_complete_message_is_edited(env, raw):
    """A header block or a body that stops early ends the edit. Nothing is
    missing here: the message stays editable and keeps every other byte."""
    imap = env.imap()
    uid = env.seed(raw, flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    has_subject = raw.startswith(b"Subject: Old")
    expected = raw.replace(b"Old", b"New", 1) if has_subject else b"Subject: New\r\n" + raw

    loaded = env.rc().load_subject(uid, "INBOX").callback("plugin.edit_subject_loaded")
    assert loaded["status"] == "ok" and loaded["subject"] == ("Old" if has_subject else ""), loaded
    result = done(env.rc().edit_subject(uid, "INBOX", "New", expected=loaded["subject"]))

    assert result["status"] == "ok", result
    assert imap.uids("INBOX") == [result["uid"]]
    after = imap.snapshot("INBOX", result["uid"])
    assert after.raw == expected
    assert_replaced(before, after, "New")


# -- test case 63: the server names a removal in the answer that still shows the message --

def assert_removed_within_one_answer(env):
    """The question was asked, the other client came first, and the server
    answered with the message and its removal."""
    [removal] = [o for o in env.observed() if "expunged" in o]
    assert removal["expunged"] is True, removal
    assert re.search(r"^\* \d+ FETCH .*^\* \d+ EXPUNGE", removal["answer"], re.M | re.S), removal


@pytest.mark.expect_errorlog(r"edit_subject: the copy UID \d+ in INBOX was removed by someone else, original UID \d+ kept")
def test_copy_removed_before_its_last_check_keeps_the_original(env):
    """The plugin saw the copy in the answer, deleted the original and then
    found neither of them ("errorlost")."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    copy_uid = imap.uidnext("INBOX")
    # first asked right before the original is deleted: is the copy there?
    env.control(expunge_before_fetch={"uid": copy_uid, "items": "(UID)", "nth": 1})

    r = env.rc("rc-sim").edit_subject(uid, "INBOX", "The copy is gone")
    result = done(r)

    assert_removed_within_one_answer(env)
    assert result["status"] == "error" and result["code"] == "errorcopygone", result
    assert ("The changed message was removed or moved by someone else before it could replace the original. "
            "The original message is unchanged.", "error") in r.messages()
    assert imap.uids("INBOX") == [uid]
    assert_same_message(before, imap.snapshot("INBOX", uid))


@pytest.mark.expect_errorlog(r"edit_subject: the original UID \d+ in INBOX was changed or removed during the edit")
def test_original_removed_before_its_last_check_does_not_come_back(env):
    """The message was flagged for deletion before the edit, and another
    client now expunges it. No flag changes, only the end of the answer tells:
    the plugin reported success, the message was back as its copy."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen", r"\Deleted"])
    copy_uid = imap.uidnext("INBOX")
    # asked at the beginning and again once the copy is verified
    env.control(expunge_before_fetch={"uid": uid, "items": "(UID FLAGS INTERNALDATE RFC822.SIZE)", "nth": 2})

    r = env.rc("rc-sim").edit_subject(uid, "INBOX", "Must not come back")
    result = done(r)

    assert_removed_within_one_answer(env)
    assert result["status"] == "error" and result["code"] == "errorchanged", result
    assert ("The message on the server is no longer the one shown in the dialog: it has been changed, "
            "moved or deleted in the meantime. Nothing was changed.", "error") in r.messages()
    assert imap.uids("INBOX") == [], "the deletion of the other client stands"
    assert imap.uidnext("INBOX") == copy_uid + 1, "the copy had been stored and was taken back"


def test_removals_of_other_messages_do_not_stop_the_edit(env):
    """Other clients remove messages all the time, on both sides of this one:
    every answer the plugin gets names two of them. A first correction asked
    again after each removal and gave up after the third answer: in the load
    tests, with 100 users in one folder, both versions of a message stayed."""
    imap = env.imap()
    ahead = [env.seed("simple.eml", flags=[r"\Seen"]) for _ in range(20)]
    uid = env.seed("attachments.eml", flags=[r"\Seen", "$label1"])
    behind = [env.seed("simple.eml", flags=[r"\Seen"]) for _ in range(20)]
    before = imap.snapshot("INBOX", uid)
    # each time the first message of the folder and the one right behind
    env.control(expunge_others_before_fetch=[f"{a},{b}" for a, b in zip(ahead, behind)])

    # one request only: the testkit begins with the first set in each of them
    result = done(env.rc("rc-sim").edit_subject(uid, "INBOX", "Busy folder", expected=before.subjects()[0]))

    removals = [o for o in env.observed() if "expunged" in o]
    assert removals
    for r in removals:
        assert r["expunged"] is True and len(re.findall(r"^\* \d+ EXPUNGE", r["answer"], re.M)) == 2, r
    assert result["status"] == "ok", result
    assert_replaced(before, imap.snapshot("INBOX", result["uid"]), "Busy folder")
    n = len(removals)
    assert n < len(ahead), "something was removed before every question"
    assert imap.uids("INBOX") == ahead[n:] + behind[n:] + [result["uid"]]


# -- test case 67: no body, because the message is gone -----------------------------

@pytest.mark.expect_errorlog(r"edit_subject: verification of the copy UID \d+ in INBOX failed: body differs")
def test_copy_removed_right_before_its_body_is_compared(env):
    """Dovecot answers with NIL. If the plugin took that for a body that did
    not arrive, it would give up the connection, could not look for the copy
    any more and would tell the user that both versions are there."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    env.control(expunge_before_fetch={"uid": imap.uidnext("INBOX"), "items": "BODY[1]", "nth": 1})

    r = env.rc("rc-sim").edit_subject(uid, "INBOX", "The copy is gone")
    result = done(r)

    [removal] = [o for o in env.observed() if "expunged" in o]
    assert removal["expunged"] is True, removal
    assert re.search(r"^\* \d+ FETCH \(.*BODY\[1\]<0> NIL.*\)", removal["answer"], re.M), removal
    assert result["status"] == "error" and result["code"] == "errorverify", result
    assert imap.uids("INBOX") == [uid]
    assert_same_message(before, imap.snapshot("INBOX", uid))


# -- test case 68: PHP ends the request in the middle -------------------------------

def plugin_files():
    """Names and sizes of the plugin's files in the temporary directory."""
    return {p.name: p.stat().st_size for p in TEMP_DIR.glob("*edit_subject*")}


@pytest.mark.expect_errorlog(r"PHP Fatal error:  Allowed memory size of \d+ bytes exhausted")
def test_files_of_an_aborted_request_go_with_the_next_edit(env):
    """After a fatal error Roundcube 1.6 and 1.7 exit before PHP reaches the
    plugin's own cleanup: the message stayed in the temporary directory. The
    next edit of the same account removes it, other accounts do not touch it."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    rc = env.rc()
    env.control(exhaust_memory_in_saved_hook=True)

    r = rc.edit_subject(uid, "INBOX", "Never finished")

    assert r.status_code == 500
    assert len(imap.uids("INBOX")) == 2, "it ended after the copy was stored"
    assert_same_message(before, imap.snapshot("INBOX", uid))
    left = plugin_files()
    if rc_major_minor() >= (1, 6):
        assert sorted(name.endswith(".lock") for name in left) == [False, True], left
        assert max(left.values()) > len(before.text), "the temporary file holds the message"
    else:
        assert left == {}

    other = env.user.replace("@", "-other@")
    with Imap("dovecot", 31143, other, PASSWORD) as other_imap:
        other_uid = other_imap.append("INBOX", load_fixture("simple.eml"))
    result = done(Roundcube("rc", other, PASSWORD).edit_subject(other_uid, "INBOX", "Another account"))
    assert result["status"] == "ok", result
    assert plugin_files() == left

    env.control()
    result = done(rc.edit_subject(uid, "INBOX", "Second attempt"))
    assert result["status"] == "ok", result
    assert_replaced(before, imap.snapshot("INBOX", result["uid"]), "Second attempt")
    assert plugin_files() == {}


# -- test case 69: options in the plugin's own file ---------------------------------

@pytest.mark.expect_errorlog(r"exceeds the message size limit of 1024 bytes")
def test_options_file_of_the_plugin_wins_over_the_main_configuration(env):
    """The main configuration of this host allows 1 MiB, the file of the
    plugin 1 KiB."""
    imap = env.imap()
    uid = env.seed(LETTER, flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    assert 1024 < before.size < 1024 * 1024

    r = env.rc("rc-pluginfile").edit_subject(uid, "INBOX", "Too large", expected="Old")
    result = done(r)

    assert result["status"] == "error" and result["code"] == "errormessagetoolarge", result
    assert ("The message exceeds the configured size limit of 1024 bytes. Nothing was changed.", "error") in r.messages()
    assert imap.uids("INBOX") == [uid]
    assert_same_message(before, imap.snapshot("INBOX", uid))


# -- test case 71: the request token with use_secure_urls ---------------------------

def test_secure_urls_with_the_right_request_token(env):
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    rc = env.rc("rc-secureurls")
    assert re.search(r"/index\.php/[A-Za-z0-9]{16}/$", rc.base), "the address carries a token"

    result = done(rc.edit_subject(uid, "INBOX", "Right token"))

    assert result["status"] == "ok", result
    assert_replaced(before, imap.snapshot("INBOX", result["uid"]), "Right token")


@pytest.mark.parametrize("token", ["0" * 32, None], ids=["wrong", "missing"])
def test_secure_urls_do_not_replace_the_request_token(env, token):
    """With use_secure_urls Roundcube checks the token in the address and no
    other: the request gets through to the plugin, which compares the request
    token itself."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    rc = env.rc("rc-secureurls")
    if token:
        rc.token = token

    r = rc.ajax("plugin.edit_subject", {"_uid": str(uid), "_mbox": "INBOX", "_subject": "Forged",
                                        "_expected": before.subjects()[0]}, token=token is not None)

    if token is None and rc_major_minor() >= (1, 7):
        # without the header this is no AJAX request for Roundcube 1.7
        assert r.status_code == 403
    else:
        result = done(r)
        assert result["status"] == "error" and result["code"] == "invalidrequest", result
        assert any(kind == "error" for _, kind in r.messages())
    assert imap.uids("INBOX") == [uid]
    assert_same_message(before, imap.snapshot("INBOX", uid))


# -- test case 71: a list where the plugin expects a text ---------------------------

SAVE, LOAD = "plugin.edit_subject", "plugin.edit_subject_load"

# Roundcube 1.4 itself warns about such a folder before the plugin runs
CORE_WARNS = [pytest.mark.expect_errorlog(r"PHP Warning:  strlen\(\) expects .* in \S+/program/steps/mail/func\.inc")
              ] if rc_major_minor() < (1, 5) else []


@pytest.mark.parametrize("action, name, code", [
    (SAVE, "_uid", "errorinvaliduid"),
    pytest.param(SAVE, "_mbox", "errorinvalidfolder", marks=CORE_WARNS),
    (SAVE, "_subject", "errorinvalidsubject"),
    (SAVE, "_expected", "invalidrequest"),
    (LOAD, "_uid", "errorinvaliduid"),
    pytest.param(LOAD, "_mbox", "errorinvalidfolder", marks=CORE_WARNS),
])
def test_list_instead_of_a_text_gives_a_clean_error(env, action, name, code):
    """PHP makes an array of "_uid[]=1". The value itself would be valid."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    data = {"_uid": str(uid), "_mbox": "INBOX", "_subject": "From a list", "_expected": before.subjects()[0]}
    data[name + "[]"] = data.pop(name)

    r = env.rc().ajax(action, data)

    assert r.status_code == 200
    result = r.callback("plugin.edit_subject_done" if action == SAVE else "plugin.edit_subject_loaded")
    assert result["status"] == "error" and result["code"] == code, result
    assert any(kind == "error" for _, kind in r.messages())
    assert imap.uids("INBOX") == [uid]
    assert_same_message(before, imap.snapshot("INBOX", uid))
