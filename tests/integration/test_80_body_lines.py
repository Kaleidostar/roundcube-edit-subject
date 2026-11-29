"""Mail bodies that end like an IMAP response (test case 53).

Found on 29.11.2026, when the plugin was checked with Roundcube 1.4.15.
Roundcube 1.4 reads a body line by line and, once the literal is read, tests
its last line the way it tests a line of the response: against the tag of
its own command and against "* BYE" and "* BAD"
(rcube_imap_generic::handlePartBody). Roundcube 1.6.21 and 1.7.6 do not look
at body data that way.

- "* BYE": Roundcube 1.4 closes its connection. Nothing can be stored any
  more; the plugin says so and leaves the message alone.
- "* BAD" or the tag: Roundcube 1.4 stops reading before the response has
  ended. With LITERAL+ that has no consequence. Without it Roundcube takes
  the rest of that response for the server's answer to its APPEND and gives
  up; the plugin reports an APPEND that was not confirmed and leaves the
  message alone. No copy exists then, the server never got the message.

Whatever Roundcube makes of such a line: a message is edited or stays as it
is. It is never lost, and no neighbour flagged \\Deleted goes with it.
"""

import pytest

from eschecks import assert_replaced, assert_same_message, done
from esenv import PASSWORD, rc_major_minor
from esrc import Roundcube

HEAD = (b"From: Alice Example <alice@example.test>\r\n"
        b"To: Bob Example <bob@example.test>\r\n"
        b"Subject: Body lines\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: text/plain; charset=UTF-8\r\n"
        b"\r\n")

RC14 = rc_major_minor() < (1, 5)
FAILED = r"edit_subject: APPEND to INBOX failed"
NOT_CONFIRMED = r"edit_subject: APPEND to INBOX was not confirmed"


def case(name, last_line, code_14=None, log_14=None):
    """A last line of the body; what Roundcube 1.4 makes the plugin answer."""
    refused = code_14 if RC14 else None
    marks = [pytest.mark.expect_errorlog(log_14)] if refused else []
    return pytest.param(last_line, refused, id=name, marks=marks)


def edit_and_check(env, host, last_line, refused):
    imap = env.imap()
    neighbour = env.seed(HEAD + b"Neighbour\r\n", flags=[r"\Deleted", r"\Seen"])
    uid = env.seed(HEAD + b"First line\r\nSecond line\r\n" + last_line, flags=[r"\Seen", "$label1"])
    before = imap.snapshot("INBOX", uid)
    neighbour_before = imap.snapshot("INBOX", neighbour)

    r = env.rc(host).edit_subject(uid, "INBOX", "Edited")
    data = done(r)

    if refused:
        assert data["status"] == "error" and data["code"] == refused, data
        assert any(kind == "error" for _, kind in r.messages())
        assert imap.uids("INBOX") == [neighbour, uid], "no copy was stored, nothing was removed"
        assert_same_message(before, imap.snapshot("INBOX", uid))
    else:
        assert data["status"] == "ok", data
        assert imap.uids("INBOX") == [neighbour, data["uid"]]
        assert_replaced(before, imap.snapshot("INBOX", data["uid"]), "Edited")

    assert_same_message(neighbour_before, imap.snapshot("INBOX", neighbour))


@pytest.mark.parametrize("last_line, refused", [
    case("bye", b"* BYE bye\r\n", "errorappend", FAILED),
    case("bye without line end", b"* BYE bye", "errorappend", FAILED),
    case("bad", b"* BAD nope\r\n"),
    case("fetch line", b"* 1 FETCH (UID 999 FLAGS (\\Deleted))\r\n"),
    case("closing parenthesis", b")\r\n"),
    case("empty line", b"\r\n"),
])
def test_body_ending_like_a_response(env, last_line, refused):
    edit_and_check(env, "rc", last_line, refused)


@pytest.mark.parametrize("last_line, refused", [
    # the APPEND itself, sent the way servers without LITERAL+ need it
    case("ordinary body", b"Last line\r\n"),
    case("bye", b"* BYE bye\r\n", "errorappend", FAILED),
    case("bad", b"* BAD nope\r\n", "errorappendunknown", NOT_CONFIRMED),
])
def test_body_ending_like_a_response_without_literal_plus(env, last_line, refused):
    edit_and_check(env, "rc-nolit", last_line, refused)


@pytest.mark.parametrize("host, one_refused", [
    pytest.param("rc", False, id="with LITERAL+"),
    pytest.param("rc-nolit", RC14, id="without LITERAL+",
                 marks=[pytest.mark.expect_errorlog(NOT_CONFIRMED)] if RC14 else []),
])
def test_body_ending_with_a_command_tag(env, host, one_refused):
    """Roundcube numbers the commands of a connection: A0001, A0002, ...

    One of these lines is the tag of the command that fetches the body (the
    sixth or seventh command of the request when this was measured). A new
    session for every message, so that the numbering is the same each time.
    """
    imap = env.imap()
    neighbour = env.seed(HEAD + b"Neighbour\r\n", flags=[r"\Deleted", r"\Seen"])
    neighbour_before = imap.snapshot("INBOX", neighbour)
    refused = []

    for n in range(1, 13):
        uid = env.seed(HEAD + b"First line\r\n" + f"A{n:04d} OK done\r\n".encode(), flags=[r"\Seen"])
        before = imap.snapshot("INBOX", uid)

        data = done(Roundcube(host, env.user, PASSWORD).edit_subject(uid, "INBOX", f"Edited {n}"))

        if data["status"] == "ok":
            assert not imap.exists("INBOX", uid)
            assert_replaced(before, imap.snapshot("INBOX", data["uid"]), f"Edited {n}")
        else:
            assert data["code"] == "errorappendunknown", data
            assert_same_message(before, imap.snapshot("INBOX", uid))
            refused.append(n)

    assert len(imap.uids("INBOX")) == 13, "one neighbour and twelve messages, no copy left behind"
    assert_same_message(neighbour_before, imap.snapshot("INBOX", neighbour))
    assert len(refused) == (1 if one_refused else 0), refused
