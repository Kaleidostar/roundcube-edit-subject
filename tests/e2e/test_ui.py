"""Browser tests (test cases 22-27, 39, 40, 44, 61, 62, 64, 65 and 72) with
Playwright and Chromium.

Server state is still checked through the independent IMAP connection.
Console errors, failed plugin requests and error log entries make every
test fail (fixtures in conftest.py).
"""

import re
import threading

import pytest
from playwright.sync_api import expect

from esload import Gate
from esmail import load_fixture
from esui import row_id
from eschecks import assert_replaced, assert_same_message
from esimap import mutf7_encode

pytestmark = pytest.mark.e2e


def mail(subject, msgid):
    raw = load_fixture("simple.eml")
    raw = raw.replace(b"Subject: Quarterly report", b"Subject: " + subject.encode())
    return raw.replace(b"<simple-1@example.test>", f"<{msgid}@example.test>".encode())


def seed_three(env, folder="INBOX"):
    return [env.seed(mail(s, f"m{i}"), folder=folder, flags=[r"\Seen"])
            for i, s in enumerate(["First mail", "Middle mail", "Last mail"])]


def save(ui, value, page=None):
    p = page or ui.page
    p.fill("#edit-subject-input", value)
    p.press("#edit-subject-input", "Enter")
    p.wait_for_selector("#edit-subject-input", state="detached")


# -- test case 22 --------------------------------------------------------------

def test_menu_entry_only_for_exactly_one_message(env, ui):
    a, b, c = seed_three(env)
    p = ui.login()

    assert ui.menu_state() == "disabled"
    ui.open_menu()
    assert p.is_visible("#message-menu a.edit-subject")
    assert p.inner_text("#message-menu a.edit-subject") == "Edit subject"
    p.keyboard.press("Escape")
    p.wait_for_selector("#message-menu a.edit-subject", state="hidden")
    # A row clicked within 200 ms after closing the menu leaves all entries of
    # this menu disabled, Roundcube's own "View source" as well (measured 7/8
    # runs with 1.6.21, 4/8 with 1.7.6, 0/8 with a 1 s pause). See esui.py.
    ui.wait_menu_settled()

    ui.select(b)
    assert ui.menu_state() == "active"

    p.click(row_id(c) + " td.subject span.fromto", modifiers=["Control"])
    p.wait_for_function("rcmail.message_list.get_selection().length == 2")
    assert ui.menu_state() == "disabled"

    p.click(row_id(a) + " td.subject span.fromto")
    p.wait_for_function("rcmail.message_list.get_selection().length == 1")
    assert ui.menu_state() == "active"


# -- test case 23 --------------------------------------------------------------

def test_edit_from_the_list(env, ui):
    imap = env.imap()
    a, b, c = seed_three(env)
    p = ui.login()
    order = ui.rows()
    position = order.index(row_id(b))

    ui.select(b)

    # Esc cancels, nothing happens
    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == "Middle mail"
    assert p.evaluate("document.activeElement.id") == "edit-subject-input"
    assert p.is_visible("#edit-subject-notice")
    p.keyboard.press("Escape")
    p.wait_for_selector("#edit-subject-input", state="detached")
    assert imap.exists("INBOX", b)

    before = imap.snapshot("INBOX", b)
    new = imap.uidnext("INBOX")

    ui.open_dialog()
    save(ui, "Mittlere Mail – geändert")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()

    # same place, still selected, old row gone, new subject in list and preview
    rows = ui.rows()
    assert rows.index(row_id(new)) == position
    assert row_id(b) not in rows
    assert len(rows) == len(order)
    assert ui.selection() == [str(new)]
    assert ui.subject_text(new) == "Mittlere Mail – geändert"
    p.frame_locator("#messagecontframe").locator("h2.subject").filter(has_text="Mittlere Mail – geändert").wait_for()
    assert f"_uid={new}" in p.frame_locator("#messagecontframe").locator("body").evaluate("() => location.href")

    # no error about the old UID, now or a moment later
    p.wait_for_timeout(1500)
    assert ui.error_messages() == []

    assert_replaced(before, imap.snapshot("INBOX", new), "Mittlere Mail – geändert")


def test_unchanged_subject_closes_without_request(env, ui):
    imap = env.imap()
    a, b, c = seed_three(env)
    p = ui.login()
    ui.select(b)
    ui.wait_idle()
    before = imap.snapshot("INBOX", b)

    requests = []
    p.on("request", lambda r: requests.append(r.url) if "plugin.edit_subject&" in r.url or r.url.endswith("plugin.edit_subject") else None)
    ui.open_dialog()
    p.press("#edit-subject-input", "Enter")
    p.wait_for_selector("#edit-subject-input", state="detached")
    p.wait_for_timeout(500)

    assert requests == []
    assert_same_message(before, imap.snapshot("INBOX", b))


# -- test case 24 --------------------------------------------------------------

def test_edit_from_the_opened_message(env, ui):
    imap = env.imap()
    uid = env.seed("attachments.eml", flags=[r"\Seen"])
    p = ui.login()
    p.goto(f"http://rc/?_task=mail&_action=show&_mbox=INBOX&_uid={uid}")
    p.wait_for_selector("h2.subject")
    ui.wait_idle()
    before = imap.snapshot("INBOX", uid)
    new = imap.uidnext("INBOX")

    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == "Unterlagen für die Sitzung"
    save(ui, "Unterlagen, neu")
    p.wait_for_url(f"**_uid={new}**")
    p.wait_for_selector("h2.subject")
    ui.wait_idle()

    assert "Unterlagen, neu" in p.inner_text("h2.subject")
    assert ui.error_messages() == []
    assert_replaced(before, imap.snapshot("INBOX", new), "Unterlagen, neu")


def open_in_window(ui):
    """Open the selected message in a window of its own."""
    ui.open_menu("a.extwin")
    with ui.context.expect_page() as popup_info:
        ui.page.click("#message-menu a.extwin")
    win = ui.watch(popup_info.value)
    win.wait_for_selector("h2.subject")
    ui.wait_idle(win)
    return win


def test_edit_in_a_separate_window_updates_the_list(env, ui):
    imap = env.imap()
    a, b, c = seed_three(env)
    p = ui.login()
    ui.select(b)
    ui.wait_idle()
    new = imap.uidnext("INBOX")
    before = imap.snapshot("INBOX", b)

    win = open_in_window(ui)
    assert "_extwin=1" in win.url

    ui.open_dialog(win)
    save(ui, "From the other window", page=win)
    win.wait_for_url(f"**_uid={new}**")
    win.wait_for_selector("h2.subject")
    assert "From the other window" in win.inner_text("h2.subject")

    # the list in the main window shows the new message, the old one is gone
    p.wait_for_selector(row_id(new))
    ui.wait_idle()
    assert row_id(b) not in ui.rows()
    assert ui.subject_text(new) == "From the other window"
    assert ui.selection() == [str(new)]
    assert ui.error_messages() == []
    assert imap.snapshot("INBOX", b) is None
    assert_replaced(before, imap.snapshot("INBOX", new), "From the other window")
    win.close()


# -- test case 25 --------------------------------------------------------------

def search(ui, text, scope=None):
    p = ui.page
    if scope:
        p.evaluate(f"rcmail.set_searchscope('{scope}')")
    p.fill("#mailsearchform", text)
    p.press("#mailsearchform", "Enter")
    p.wait_for_function("rcmail.env.search_request")
    ui.wait_idle()
    p.wait_for_load_state("networkidle")


def test_edit_with_active_search(env, ui):
    imap = env.imap()
    a = env.seed(mail("Report Alpha", "ra"), flags=[r"\Seen"])
    b = env.seed(mail("Report Beta", "rb"), flags=[r"\Seen"])
    env.seed(mail("Something else", "se"), flags=[r"\Seen"])
    p = ui.login()

    search(ui, "Report")
    assert sorted(ui.rows()) == sorted([row_id(a), row_id(b)])

    ui.select(a)
    ui.wait_idle()
    new = imap.uidnext("INBOX")
    ui.open_dialog()
    save(ui, "Report Alpha 2")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()

    assert sorted(ui.rows()) == sorted([row_id(new), row_id(b)])
    assert ui.selection() == [str(new)]
    assert p.evaluate("rcmail.env.search_request") is not None

    # paging through the result is served from the refreshed search set
    p.evaluate("rcmail.list_mailbox(rcmail.env.mailbox, 1)")
    ui.wait_idle()
    p.wait_for_selector(row_id(new))
    assert sorted(ui.rows()) == sorted([row_id(new), row_id(b)])
    assert ui.error_messages() == []


def test_edit_in_search_across_folders(env, ui):
    imap = env.imap()
    folder = "Archiv 2019"
    mbox = mutf7_encode(folder)
    a = env.seed(mail("Report Alpha", "ra"), flags=[r"\Seen"])
    b = env.seed(mail("Report Beta", "rb"), folder=folder, flags=[r"\Seen"])
    p = ui.login()

    search(ui, "Report", scope="all")
    assert sorted(ui.rows()) == sorted([row_id(f"{a}-INBOX"), row_id(f"{b}-{mbox}")])

    ui.select(f"{b}-{mbox}")
    ui.wait_idle()
    before = imap.snapshot(folder, b)
    new = imap.uidnext(folder)
    ui.open_dialog()
    save(ui, "Report Beta (archiviert)")
    p.wait_for_selector(row_id(f"{new}-{mbox}"))
    ui.wait_idle()

    assert sorted(ui.rows()) == sorted([row_id(f"{a}-INBOX"), row_id(f"{new}-{mbox}")])
    assert ui.selection() == [f"{new}-{mbox}"]
    assert ui.error_messages() == []
    # the folder of the message counts, not the folder shown
    assert_replaced(before, imap.snapshot(folder, new), "Report Beta (archiviert)")
    assert imap.snapshot("INBOX", a).subjects() == ["Report Alpha"]


def show_threads(ui):
    ui.page.evaluate("rcmail.set_list_options(null, undefined, undefined, 1)")
    ui.page.wait_for_function("rcmail.env.threading")
    ui.wait_idle()


def test_edit_in_search_across_folders_in_thread_view(env, ui):
    """In the thread view the list is reloaded after saving. In results from
    several folders the ID of a row is not the UID alone; with 1.0.4 the
    edited message was not selected any more."""
    a = env.seed(mail("Report Alpha", "ra"), flags=[r"\Seen"])
    b = env.seed(mail("Report Beta", "rb"), folder="Archiv", flags=[r"\Seen"])
    new = env.imap().uidnext("Archiv")
    p = ui.login()
    show_threads(ui)
    search(ui, "Report", scope="all")

    ui.select(f"{b}-Archiv")
    ui.open_dialog()
    save(ui, "Report Beta (archiviert)")
    p.wait_for_selector(row_id(f"{new}-Archiv"))
    ui.wait_idle()

    assert sorted(ui.rows()) == sorted([row_id(f"{a}-INBOX"), row_id(f"{new}-Archiv")])
    assert ui.selection() == [f"{new}-Archiv"]


def test_edit_in_thread_view(env, ui):
    imap = env.imap()
    t1, t2, t3 = [env.seed(f"thread-{i}.eml", flags=[r"\Seen"]) for i in (1, 2, 3)]
    p = ui.login()

    show_threads(ui)
    p.evaluate("rcmail.message_list.expand_all()")
    p.wait_for_selector(row_id(t2), state="visible")

    ui.select(t2)
    ui.wait_idle()
    before = imap.snapshot("INBOX", t2)
    new = imap.uidnext("INBOX")
    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == "Re: Projekt Kickoff"
    save(ui, "Re: Projekt Kickoff (Notizen)")

    p.wait_for_selector(row_id(new), state="visible")
    ui.wait_preview(new)
    p.wait_for_function(f"rcmail.message_list.get_selection().join() == '{new}'")

    rows = ui.rows()
    assert row_id(t2) not in rows
    assert {row_id(t1), row_id(new), row_id(t3)} <= set(rows)
    # still one thread: the edited message keeps its place below the root
    assert str(p.evaluate(f"rcmail.message_list.rows['{new}'].parent_uid")) == str(t1)
    assert ui.subject_text(new) == "Re: Projekt Kickoff (Notizen)"
    assert ui.error_messages() == []
    assert_replaced(before, imap.snapshot("INBOX", new), "Re: Projekt Kickoff (Notizen)")


# -- test case 26 --------------------------------------------------------------

@pytest.mark.parametrize("language, menu, title, label, notice", [
    ("de-DE", "Betreff bearbeiten", "Betreff bearbeiten", "Betreff",
     "Die Mail wird auf dem Server durch eine geänderte Fassung ersetzt."),
    ("en-US", "Edit subject", "Edit subject", "Subject",
     "The message is replaced on the server by a modified copy."),
])
def test_labels_in_german_and_english(env, ui_factory, language, menu, title, label, notice):
    ui = ui_factory(language)
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    p = ui.login()
    ui.select(uid)
    ui.wait_idle()

    ui.open_menu()
    assert p.inner_text("#message-menu a.edit-subject") == menu
    p.click("#message-menu a.edit-subject")
    p.wait_for_selector("#edit-subject-input", state="visible")

    assert p.inner_text(".ui-dialog .ui-dialog-title") == title
    assert p.inner_text(".edit-subject-dialog label") == label
    assert p.inner_text("#edit-subject-notice") == notice


def test_error_message_in_the_users_language(env, ui_factory):
    ui = ui_factory("de-DE")
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    p = ui.login()
    ui.select(uid)
    ui.wait_idle()

    ui.open_dialog()
    p.fill("#edit-subject-input", "x" * 501)
    p.press("#edit-subject-input", "Enter")

    # checked in the browser already, the dialog stays open
    p.wait_for_selector("#messagestack div.error")
    assert "höchstens 500 Zeichen" in ui.error_messages()[0]
    assert p.is_visible("#edit-subject-input")


# -- test case 39 --------------------------------------------------------------

def hold_load_request(page):
    """Keep the answer to the next load request back until release() is called."""
    held = {}

    def handler(route):
        if "plugin.edit_subject_load" in route.request.url and "route" not in held:
            held["route"] = route
        else:
            route.continue_()

    page.route("**/*", handler)

    def wait():
        for _ in range(100):
            if "route" in held:
                return
            page.wait_for_timeout(50)
        raise AssertionError("no load request was sent")

    def release():
        with page.expect_response(lambda r: "plugin.edit_subject_load" in r.url):
            held["route"].continue_()
        # time for the client to act on the answer
        page.wait_for_timeout(700)

    return wait, release


def test_answer_after_a_folder_switch_opens_no_dialog(env, ui):
    """With 1.0.0 the dialog opened with the subject of the message in the
    folder left behind, and saving changed the message that has the same
    UID in the folder shown now (measured with a delayed answer)."""
    imap = env.imap()
    a = env.seed(mail("Inbox mail", "ia"), flags=[r"\Seen"])
    a2 = env.seed(mail("Second inbox mail", "ib"), flags=[r"\Seen"])
    b = env.seed(mail("Archive mail", "ar"), folder="Archiv", flags=[r"\Seen"])
    assert a == b, "both folders start with the same UID"
    before = {("INBOX", a): imap.snapshot("INBOX", a), ("Archiv", b): imap.snapshot("Archiv", b)}
    p = ui.login()
    wait, release = hold_load_request(p)

    ui.select(a)
    ui.open_menu()
    p.click("#message-menu a.edit-subject")
    wait()

    # the user does not wait: another row (its preview ends Roundcube's busy
    # state), then another folder
    p.click(row_id(a2) + " td.subject span.fromto")
    ui.wait_preview(a2)
    p.click('#mailboxlist a[rel="Archiv"]')
    p.wait_for_function("rcmail.env.mailbox == 'Archiv'")
    p.wait_for_selector(row_id(b))
    ui.wait_idle()

    release()

    assert p.locator("#edit-subject-input").count() == 0, "a dialog for a message of another folder"
    assert ui.error_messages() == []
    for (folder, uid), snap in before.items():
        assert_same_message(snap, imap.snapshot(folder, uid))


def test_dialog_stays_bound_to_its_message(env, ui):
    """The answer arrives after another row was selected: the dialog still
    edits the message it was opened for, whatever is selected by then."""
    imap = env.imap()
    a, b, c = seed_three(env)
    before = imap.snapshot("INBOX", a)
    untouched = imap.snapshot("INBOX", b)
    new = imap.uidnext("INBOX")
    p = ui.login()
    wait, release = hold_load_request(p)

    ui.select(a)
    ui.open_menu()
    p.click("#message-menu a.edit-subject")
    wait()
    p.click(row_id(b) + " td.subject span.fromto")
    ui.wait_preview(b)

    release()
    p.wait_for_selector("#edit-subject-input", state="visible")
    assert p.input_value("#edit-subject-input") == "First mail"
    save(ui, "First mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()

    assert_replaced(before, imap.snapshot("INBOX", new), "First mail, edited")
    assert_same_message(untouched, imap.snapshot("INBOX", b))
    assert row_id(a) not in ui.rows()
    assert ui.subject_text(new) == "First mail, edited"
    assert ui.selection() == [str(b)], "the selection is the user's"
    assert ui.error_messages() == []


# -- test case 40 --------------------------------------------------------------

def test_forged_channel_messages_are_ignored(env, ui):
    """Every page of the same origin can write to the channel that tells
    other windows about a replaced message. With 1.0.0 names like "__proto__"
    counted as rows: the list was reloaded, the selection became
    ['__proto__'], an object as folder name ended in a script error."""
    a, b, c = seed_three(env)
    p = ui.login()
    ui.select(b)
    ui.wait_idle()
    user = p.evaluate("rcmail.env.user_id")
    assert isinstance(user, str) and user

    lists = []
    p.on("request", lambda r: lists.append(r.url) if "_action=list" in r.url else None)

    def post(message):
        p.evaluate("""m => { const c = new BroadcastChannel('roundcube.edit_subject'); c.postMessage(m); c.close(); }""", message)
        p.wait_for_timeout(300)
        ui.wait_idle()

    for forged in (
        {"user": user, "old_uid": "__proto__", "uid": "__proto__", "mbox": "INBOX"},
        {"user": user, "old_uid": "constructor", "uid": a, "mbox": "INBOX"},
        {"user": user, "old_uid": b, "uid": "__proto__", "mbox": "INBOX"},
        {"user": user, "old_uid": b, "uid": a, "mbox": {"toString": "INBOX"}},
        {"user": [user], "old_uid": b, "uid": a, "mbox": "INBOX"},
        {"user": user, "old_uid": [b], "uid": a, "mbox": "INBOX"},
        {"user": "someone-else", "old_uid": b, "uid": a, "mbox": "INBOX"},
        {"user": user, "old_uid": b, "uid": a, "mbox": "Other"},
        "text", 5, None,
    ):
        post(forged)

    assert lists == [], "no forged message may reload the list"
    assert ui.selection() == [str(b)]

    # the check can fail: a well-formed message about a row of this list is acted on
    post({"user": user, "old_uid": b, "uid": a, "mbox": "INBOX"})
    p.wait_for_function(f"rcmail.message_list.get_selection().join() == '{a}'")
    assert len(lists) == 1


def test_length_check_does_not_block_the_page(env, ui):
    """The clean-up before counting took quadratic time for white space in
    the middle: 4 s for 80000 spaces, and the dialog is filled with whatever
    subject a sender chose."""
    env.seed("simple.eml", flags=[r"\Seen"])
    p = ui.login()

    ms, length = p.evaluate("""() => {
        const s = 'a' + ' '.repeat(80000) + 'b', t = performance.now(), n = rcmail.edit_subject_length(s);
        return [performance.now() - t, n];
    }""")

    assert length == 80002
    assert ms < 300, f"{ms:.0f} ms for 80002 characters"
    # same result as before for ordinary input
    assert p.evaluate(r"rcmail.edit_subject_length('    Grüße 😀\t\n')") == 7
    assert p.evaluate("rcmail.edit_subject_length('')") == 0


# -- test case 44 --------------------------------------------------------------

def hold_save_request(page):
    """Keep the next save request back until release() is called."""
    held = {}

    def is_save(request):
        return (request.method == "POST" and "_action=plugin.edit_subject" in request.url
                and "plugin.edit_subject_load" not in request.url)

    def handler(route):
        if is_save(route.request) and "route" not in held:
            held["route"] = route
        else:
            route.continue_()

    page.route("**/*", handler)

    def wait():
        for _ in range(100):
            if "route" in held:
                return
            page.wait_for_timeout(50)
        raise AssertionError("no save request was sent")

    def release():
        with page.expect_response(lambda r: is_save(r.request)):
            held["route"].continue_()
        # time for the client to act on the answer - and for the list reload
        # and the preview that must not follow
        page.wait_for_timeout(2500)

    return wait, release


def close_dialog(page):
    """Close the dialog without saving, or before the answer has arrived."""
    page.keyboard.press("Escape")
    page.wait_for_selector("#edit-subject-input", state="detached")


@pytest.mark.parametrize("old_uid_in_the_other_folder", [True, False])
def test_answer_to_saving_after_a_folder_switch_leaves_the_other_list_alone(env, ui, old_uid_in_the_other_folder):
    """The save request takes a while and the user moves on to another
    folder. With 1.0.1 the answer was applied to the list shown by then: the
    row of the message with the old UID number vanished from it, or - if
    there was none - the message with the new UID number was selected,
    previewed and thereby marked as read (measured with a held request).
    The dialog now stays in front until the answer is there (test case 61),
    but the user can close it before that."""
    imap = env.imap()
    a = env.seed(mail("Inbox one", "i1"), flags=[r"\Seen"])
    a2 = env.seed(mail("Inbox two", "i2"), flags=[r"\Seen"])
    new = imap.uidnext("INBOX")
    others = [env.seed(mail(f"Archive {i}", f"ar{i}"), folder="Archiv") for i in (1, 2, 3)]  # unread
    assert others[0] == a and others[2] == new, "the folders share their UID numbers"
    if not old_uid_in_the_other_folder:
        imap.store("Archiv", others[0], "+FLAGS", [r"\Deleted"])
        imap.conn.expunge()
        others = others[1:]
    before = {u: imap.snapshot("Archiv", u) for u in others}
    p = ui.login()
    wait, release = hold_save_request(p)

    ui.select(a)
    ui.open_dialog()
    p.fill("#edit-subject-input", "Inbox one, edited")
    p.press("#edit-subject-input", "Enter")
    wait()
    close_dialog(p)

    # the user does not wait: another row (its preview ends Roundcube's busy
    # state), then another folder
    p.click(row_id(a2) + " td.subject span.fromto")
    ui.wait_preview(a2)
    p.click('#mailboxlist a[rel="Archiv"]')
    p.wait_for_function("rcmail.env.mailbox == 'Archiv'")
    p.wait_for_selector(row_id(others[-1]))
    ui.wait_idle()
    rows = ui.rows()

    release()
    ui.wait_idle()

    assert ui.rows() == rows, "rows of the other folder"
    assert ui.selection() == []
    for uid, snap in before.items():
        assert_same_message(snap, imap.snapshot("Archiv", uid))  # in particular still unread
    assert imap.snapshot("INBOX", a) is None
    assert imap.snapshot("INBOX", new).subjects() == ["Inbox one, edited"]


def test_answer_to_saving_after_a_new_search_does_not_select_in_its_context(env, ui):
    """A late answer must not select the edited message in a new search. The
    user has closed the dialog before it arrived."""
    a = env.seed(mail("Report old", "old"), flags=[r"\Seen"])
    other = env.seed(mail("Report other", "report"), flags=[r"\Seen"])
    imap = env.imap()
    new = imap.uidnext("INBOX")
    before_other = imap.snapshot("INBOX", other)
    p = ui.login()
    wait, release = hold_save_request(p)

    ui.select(a)
    ui.open_dialog()
    p.fill("#edit-subject-input", "Report edited")
    p.press("#edit-subject-input", "Enter")
    wait()
    close_dialog(p)

    # Another preview ends Roundcube's busy state. In the new search the old
    # row is selected deliberately: an unbound answer would move that
    # selection to the new UID, a bound answer must not do that.
    p.click(row_id(other) + " td.subject span.fromto")
    ui.wait_preview(other)
    p.fill("#mailsearchform", "Report")
    p.press("#mailsearchform", "Enter")
    p.wait_for_function("rcmail.env.search_request")
    ui.wait_idle()
    p.wait_for_selector(row_id(other))
    p.wait_for_selector(row_id(a))
    p.click(row_id(a) + " td.subject span.fromto")
    ui.wait_preview(a)
    assert ui.selection() == [str(a)]

    release()
    ui.wait_idle()

    assert ui.selection() == [], "the late answer must not select in the new search"
    assert_same_message(before_other, imap.snapshot("INBOX", other))
    assert imap.snapshot("INBOX", a) is None
    assert imap.snapshot("INBOX", new).subjects() == ["Report edited"]


def test_pending_selection_is_not_used_in_a_new_search(env, ui):
    a = env.seed(mail("Report old", "old"), flags=[r"\Seen"])
    env.seed(mail("Report other", "other"), flags=[r"\Seen"])
    p = ui.login()
    search(ui, "Report")

    p.evaluate(f"rcmail.edit_subject_remember('{a}')")
    search(ui, "Report old")
    assert ui.rows() == [row_id(a)]
    assert ui.selection() == []

    p.evaluate("rcmail.edit_subject_select_pending()")

    assert ui.selection() == [], "a pending selection from another search must be discarded"


# -- test case 61 --------------------------------------------------------------

def action_url(action):
    """Pattern for the URL of a Roundcube action."""
    return re.compile(rf"[?&]_action={re.escape(action)}(&|$)")


def requests_for(page, action):
    """List of the requests the page sends for an action from now on."""
    sent = []
    page.on("request", lambda r: sent.append(r) if action_url(action).search(r.url) else None)
    return sent


def hold_request(page, action, times=1):
    """Keep the next request for an action back until release() is called.

    release() returns when the page has dealt with the answer: Roundcube
    reports that with an event, after the callbacks of the plugins. Nothing
    has to be waited for then to see that something did not happen.

    To keep two requests back at the same time ask for three: once the last
    route of a page is used up, Playwright stops intercepting, and the
    browser sends whatever is still held.
    """
    held = []
    page.route(action_url(action), lambda route: held.append(route), times=times)

    def wait(nth=0):
        for _ in range(100):
            if len(held) > nth:
                return held[nth]
            page.wait_for_timeout(50)
        raise AssertionError(f"no request for {action} was sent")

    def release(nth=0):
        page.evaluate("""action => {
            window.__es_answered = false;
            rcmail.addEventListener('responseafter' + action, () => { window.__es_answered = true; });
        }""", action)
        held[nth].continue_()
        page.wait_for_function("window.__es_answered")

    return wait, release


def press_save(ui, value):
    """Type a subject and press Enter, without waiting for the answer."""
    ui.page.fill("#edit-subject-input", value)
    ui.page.press("#edit-subject-input", "Enter")


def click_message(ui, uid):
    """Select a message while the menu may still be closing.

    ui.select() also waits for the state of the menu entry, and Elastic loses
    a state that is set during that time (see esui.py).
    """
    ui.page.click(row_id(uid) + " td.subject span.fromto")
    ui.wait_preview(uid)


def delete_selected(page):
    """Delete as soon as Roundcube takes commands: it ignores them without a
    word while it loads the preview of a message."""
    with page.expect_response(lambda r: action_url("move").search(r.url)):
        page.wait_for_function("() => !rcmail.busy && (rcmail.command('delete'), true)")


def check_for_new_mail(ui):
    with ui.page.expect_response(lambda r: action_url("refresh").search(r.url)):
        ui.page.evaluate("rcmail.refresh()")  # Roundcube does that every minute
    ui.wait_idle()


def open_context_menu(page, uid):
    """Stand-in for the contextmenu plugin of another author, it does what
    the versions 3.0 to 3.3.1 do. The menu opens on a message that is not
    selected and leaves the selection alone. It raises "select" twice with
    the preview switched off. Until it closes the list reports the message
    of the menu as the selected one, except in the second of these events."""
    page.evaluate("""uid => {
        const list = rcmail.message_list, frame = rcmail.env.contentframe;
        if (window.__es_context_menu === undefined) {
            list.addEventListener('getselection', props => {
                if (window.__es_context_menu) {
                    props.res = [window.__es_context_menu];
                    return false;
                }
            });
        }
        window.__es_context_menu = uid;
        rcmail.env.contentframe = null;
        list.triggerEvent('select');
        window.__es_context_menu = null;
        list.triggerEvent('select');
        window.__es_context_menu = uid;
        rcmail.env.contentframe = frame;
    }""", str(uid))


def close_context_menu(page):
    page.evaluate("() => { window.__es_context_menu = null; }")


def is_covered(page, selector):
    """Whether a click on this element would hit the dialog or its overlay."""
    return page.locator(selector).first.evaluate("""e => {
        const r = e.getBoundingClientRect(),
            hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        return !!hit && !!hit.closest('.ui-dialog, .ui-widget-overlay');
    }""")


def test_dialog_stays_open_until_the_answer_is_there(env, ui):
    """With 1.0.4 the dialog closed as soon as the request was sent. The row
    of the old message still stood in the list, and the user could change
    list, folder and search before the answer changed them as well."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    order = ui.rows()
    behind = [row_id(c) + " td.subject", '#mailboxlist a[rel="INBOX"]', "#mailsearchform"]
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    assert [is_covered(p, x) for x in behind] == [False, False, False]
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()

    assert p.is_visible("#edit-subject-input"), "closed before the answer"
    assert p.input_value("#edit-subject-input") == "Middle mail, edited"
    assert p.evaluate("document.getElementById('edit-subject-input').readOnly")
    assert p.is_disabled(".ui-dialog-buttonpane button.mainaction")
    assert [is_covered(p, x) for x in behind] == [True, True, True]

    release()

    assert p.locator(".ui-dialog").count() == 0, "still open after the answer"
    assert [is_covered(p, x) for x in behind] == [False, False, False]
    assert ui.rows() == [row_id(new) if x == row_id(b) else x for x in order]
    assert ui.subject_text(new) == "Middle mail, edited"
    assert ui.selection() == [str(new)]


def test_pressing_enter_again_sends_one_request(env, ui):
    """The dialog still gets the key while it waits for the answer. A second
    request would find the lock of the first, and the user would read that
    another edit is already running."""
    a, b, c = seed_three(env)
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    saves = requests_for(p, "plugin.edit_subject")
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()
    for _ in range(3):
        p.keyboard.press("Enter")
    assert p.is_visible("#edit-subject-input"), "closed by the second Enter"
    release()

    assert len(saves) == 1
    assert ui.error_messages() == []
    assert imap.uids("INBOX") == [a, c, new]
    assert imap.snapshot("INBOX", new).subjects() == ["Middle mail, edited"]


@pytest.mark.parametrize("how", ["Enter", "click"])
def test_escape_closes_the_dialog_while_it_waits(env, ui, how):
    """A button that gets disabled loses the focus, and jQuery UI hears the
    Escape key only while the focus is in the dialog."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    p.fill("#edit-subject-input", "Middle mail, edited")
    if how == "click":
        p.click(".ui-dialog-buttonpane button.mainaction")
    else:
        p.press("#edit-subject-input", "Enter")
    wait()
    assert p.evaluate("document.activeElement.id") == "edit-subject-input"
    close_dialog(p)
    release()

    # saving went on
    assert ui.subject_text(new) == "Middle mail, edited"
    assert ui.selection() == [str(new)]


def test_dialog_can_be_cancelled_on_a_phone(env, ui):
    """On a narrow screen Elastic shows its messages at the bottom, where
    the dialog has its buttons, and hides the cross in the title bar."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    p.set_viewport_size({"width": 375, "height": 700})
    p.wait_for_selector("html.layout-phone")
    wait, release = hold_request(p, "plugin.edit_subject")

    click_message(ui, b)
    p.evaluate("rcmail.command('plugin.edit_subject')")
    p.wait_for_selector("#edit-subject-input")
    press_save(ui, "Middle mail, edited")
    wait()
    assert not p.is_visible(".ui-dialog-titlebar-close")
    p.wait_for_selector("#messagestack div.loading")
    p.click(".ui-dialog-buttonpane button.cancel", timeout=3000)
    p.wait_for_selector("#edit-subject-input", state="detached")
    release()

    assert env.imap().snapshot("INBOX", new).subjects() == ["Middle mail, edited"]


@pytest.mark.parametrize("fail, message", [
    (lambda route: route.fulfill(status=500), "Server Error! (Internal Server Error)"),
    (lambda route: route.abort(), "Connection Error (Failed to reach the server)!"),
], ids=["server error", "no connection"])
def test_dialog_closes_when_the_request_fails(env, ui, fail, message):
    """The answer of the plugin never arrives. The dialog must not wait for
    it for good, it covers the whole page."""
    a, b, c = seed_three(env)
    imap = env.imap()
    before = imap.snapshot("INBOX", b)
    p = ui.login()
    wait, _ = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Never stored")
    fail(wait())
    p.wait_for_selector("#messagestack div.error")
    p.wait_for_selector("#edit-subject-input", state="detached")

    assert ui.error_messages() == [message]
    assert_same_message(before, imap.snapshot("INBOX", b))

    # the page can be used as before
    new = imap.uidnext("INBOX")
    ui.select(c)
    ui.open_dialog()
    save(ui, "Last mail, edited")
    p.wait_for_selector(row_id(new))
    assert ui.selection() == [str(new)]
    assert imap.snapshot("INBOX", new).subjects() == ["Last mail, edited"]

    # the browser reports the failure provoked here, and nothing else
    assert [x for x in ui.problems if "500" not in x and "net::ERR_FAILED" not in x] == []
    ui.problems.clear()


def test_dialog_closes_when_another_plugin_stops_the_request(env, ui):
    """A handler for Roundcube's event "request<action>" that returns false
    stops the request, there is nothing to wait for."""
    a, b, c = seed_three(env)
    imap = env.imap()
    before = imap.snapshot("INBOX", b)
    p = ui.login()
    saves = requests_for(p, "plugin.edit_subject")
    p.evaluate("rcmail.addEventListener('requestplugin.edit_subject', () => false)")

    ui.select(b)
    ui.open_dialog()
    save(ui, "Never sent")

    assert saves == []
    assert not p.evaluate("rcmail.busy")
    assert_same_message(before, imap.snapshot("INBOX", b))


@pytest.mark.parametrize("where", [
    "rcmail.addEventListener('responseafterplugin.edit_subject', fail)",
    "rcmail.message_list.addEventListener('select', fail)",
], ids=["answer", "list"])
def test_dialog_closes_when_another_plugin_fails(env, ui, where):
    """Other plugins may react to the answer or to the new row. After an
    error in one of them jQuery calls nobody else: a dialog that waits for
    the end of the request would lock the page though the mail is saved."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()

    ui.select(b)
    ui.open_dialog()
    p.evaluate("() => { const fail = () => { throw new Error('another plugin'); }; " + where + "; }")
    save(ui, "Middle mail, edited")

    assert ui.rows().count(row_id(new)) == 1
    assert env.imap().snapshot("INBOX", new).subjects() == ["Middle mail, edited"]
    # the browser reports the failure provoked here, and nothing else
    assert ui.problems and [x for x in ui.problems if "another plugin" not in x] == []
    ui.problems.clear()


def test_focus_moves_on_to_the_new_row(env, ui):
    """The "More" menu takes the focus from the list, a keyboard shortcut or
    a context menu of another plugin does not. If the dialog closed after the
    change, the focus would return to a row that is gone, and with 1.7.7 the
    next Tab would start at the top of the page."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    row = "(e => { const tr = e && e.closest('tr'); return tr ? '#' + tr.id : e.tagName; })(document.activeElement)"

    ui.select(b)
    p.focus(row_id(b) + " td.subject")
    assert p.evaluate(row) == row_id(b)
    p.evaluate("rcmail.command('plugin.edit_subject')")
    p.wait_for_selector("#edit-subject-input", state="visible")
    save(ui, "Middle mail, edited")
    ui.wait_preview(new)

    assert ui.selection() == [str(new)]
    assert p.evaluate(row) == row_id(new)


def test_answer_closes_only_its_own_dialog(env, ui):
    """The user closes the dialog while it waits and edits another message.
    The first answer arrives while the second one is awaited."""
    a, b, c = seed_three(env)
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()

    wait, release = hold_request(p, "plugin.edit_subject", times=3)

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()
    close_dialog(p)
    click_message(ui, c)
    ui.open_dialog()
    press_save(ui, "Last mail, edited")
    wait(1)
    release()

    assert p.is_visible("#edit-subject-input"), "closed by the answer to another request"
    assert p.input_value("#edit-subject-input") == "Last mail, edited"

    release(1)

    assert p.locator(".ui-dialog").count() == 0, "still open after the answer"
    assert imap.uids("INBOX") == [a, new, new + 1]
    assert [imap.snapshot("INBOX", u).subjects() for u in (new, new + 1)] == [["Middle mail, edited"], ["Last mail, edited"]]


def test_answer_about_another_folder_does_not_close_the_dialog(env, ui):
    """The same, but the second message lies in another folder and has the
    same UID there."""
    a = env.seed(mail("Inbox mail", "ia"), flags=[r"\Seen"])
    b = env.seed(mail("Archive mail", "ar"), folder="Archiv", flags=[r"\Seen"])
    assert a == b, "both folders start with the same UID"
    p = ui.login()
    wait, release = hold_request(p, "plugin.edit_subject", times=3)

    ui.select(a)
    ui.open_dialog()
    press_save(ui, "Inbox mail, edited")
    wait()
    close_dialog(p)
    p.evaluate("rcmail.set_busy(false)")
    p.click('#mailboxlist a[rel="Archiv"]')
    p.wait_for_function("rcmail.env.mailbox == 'Archiv'")
    ui.wait_idle()
    ui.wait_menu_settled()
    click_message(ui, b)
    ui.open_dialog()
    press_save(ui, "Archive mail, edited")
    wait(1)
    release()

    assert p.is_visible("#edit-subject-input"), "closed by the answer about another folder"
    release(1)
    assert p.locator(".ui-dialog").count() == 0, "still open after the answer"


def test_search_and_delete_all_only_after_the_answer(env, ui):
    """With 1.0.4 the user could search again while the server was still
    working on the edit. Its answer brought the old search back: the list
    showed the two messages of the new search, but "All" and Delete moved
    the four of the old one to the trash."""
    imap = env.imap()
    a, b, c, d = [env.seed(mail(s, f"r{i}"), flags=[r"\Seen"]) for i, s in enumerate(
        ["Report one, draft", "Report one, notes", "Report two", "Report three"])]
    p = ui.login()
    search(ui, "Report")
    assert len(ui.rows()) == 4
    order = []
    p.on("response", lambda r: order.append("answer") if action_url("plugin.edit_subject").search(r.url) else None)
    p.on("request", lambda r: order.append("search") if action_url("search").search(r.url) else None)

    # an edit that takes the server two seconds
    gate = Gate([env])
    ui.select(a)
    ui.open_dialog()
    press_save(ui, "Report one, final")
    assert gate.wait_for(1) == 1
    threading.Timer(2, gate.open).start()

    # The user does not wait: another row (its preview ends Roundcube's busy
    # state), then a new search. Playwright clicks as soon as nothing covers
    # the row any more.
    click_message(ui, c)
    order.append("click")
    search(ui, "Report one")
    shown = sorted(p.locator("#messagelist tbody tr span.subject a").all_inner_texts())
    with p.expect_response(lambda r: action_url("move").search(r.url)):
        p.evaluate("rcmail.command('select-all'); rcmail.command('delete')")

    assert shown == ["Report one, final", "Report one, notes"]
    assert sorted(s for u in imap.uids("Trash") for s in imap.snapshot("Trash", u).subjects()) == shown
    assert imap.uids("INBOX") == [c, d]
    assert order == ["answer", "click", "search"]
    gate.remove()


# -- test case 62 --------------------------------------------------------------

def test_other_message_clicked_during_the_reload(env, ui):
    """In the thread view the list is reloaded after saving. With 1.0.4 the
    edited message was selected at the end of it even if the user had
    clicked another one meanwhile, and Delete then hit the edited one."""
    a, b, c = seed_three(env)
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    wait, release = hold_request(p, "list")

    ui.select(b)
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    wait()
    click_message(ui, c)
    release()

    assert sorted(ui.rows()) == sorted(row_id(x) for x in (a, c, new))
    assert ui.selection() == [str(c)]
    delete_selected(p)
    assert imap.uids("INBOX") == [a, new]


@pytest.mark.parametrize("window", [False, True], ids=["threads", "another window"])
def test_edited_message_clicked_during_the_reload(env, ui, window):
    """Its old row still stands there, a click on it means the edited message."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = win = ui.login()
    if not window:
        show_threads(ui)
    ui.select(b)
    if window:
        ui.wait_idle()
        win = open_in_window(ui)
    wait, release = hold_request(p, "list")

    ui.open_dialog(win)
    save(ui, "Middle mail, edited", page=win)
    wait()
    p.wait_for_timeout(600)  # two clicks within 500 ms are a double click
    p.click(row_id(b) + " td.subject span.fromto")
    release()

    assert sorted(ui.rows()) == sorted(row_id(x) for x in (a, c, new))
    assert ui.selection() == [str(new)]
    ui.wait_preview(new)
    # Roundcube has also asked for the preview of the old message, it is gone
    assert [x for x in ui.problems if "410" not in x] == []
    ui.problems.clear()


@pytest.mark.parametrize("edited", [True, False], ids=["the edited one", "clicked during the reload"])
def test_delete_takes_only_the_first_message_of_an_open_thread(env, ui, edited):
    """The list comes back with its threads collapsed, and in a collapsed
    thread Delete and Move take all messages if the first one is selected.
    With 1.0.4 the edit of the first message of an open thread was enough."""
    t1, t2, t3 = [env.seed(f"thread-{i}.eml", flags=[r"\Seen"]) for i in (1, 2, 3)]
    other = env.seed(mail("Other mail", "o1"), flags=[r"\Seen"])
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    p.evaluate("rcmail.message_list.expand_all()")
    p.wait_for_selector(row_id(t2), state="visible")
    wait, release = hold_request(p, "list")

    ui.select(t1 if edited else other)
    ui.open_dialog()
    save(ui, "Edited")
    wait()
    if not edited:
        click_message(ui, t1)
    release()

    first = new if edited else t1
    assert {row_id(x) for x in (first, t2, t3)} <= set(ui.rows()), "the thread is collapsed"
    assert ui.selection() == [str(first)]
    delete_selected(p)
    assert imap.uids("INBOX") == ([t2, t3, other] if edited else [t2, t3, new])


@pytest.mark.parametrize("threads", [False, True], ids=["flat", "threads"])
def test_message_that_is_only_ticked_is_not_opened(env, ui, threads):
    """The user has ticked the message (or clicked it with Ctrl), it is not
    in the preview and still unread. With 1.0.4 it was opened after the
    edit, and thereby marked as read."""
    a = env.seed(mail("First mail", "m0"), flags=[r"\Seen"])
    b = env.seed(mail("Middle mail", "m1"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    if threads:
        show_threads(ui)
    previews = requests_for(p, "preview")

    p.click(row_id(b) + " td.subject span.fromto", modifiers=["Control"])
    open_context_menu(p, a)  # selects nothing
    close_context_menu(p)
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()
    p.wait_for_timeout(600)  # Roundcube opens a selected message after 400 ms at the latest

    assert previews == []
    assert r"\Seen" not in imap.snapshot("INBOX", new).flags
    # still ticked; the reloaded list has nothing ticked at all
    assert ui.selection() == ([] if threads else [str(new)])


def test_message_selected_with_the_menu_is_not_opened(env, ui):
    """The menu "Select" ticks messages as well: "Unread" selects the only
    unread one here, and Roundcube does not open it."""
    first = env.seed(mail("First mail", "m0"), flags=[r"\Seen"])
    unread = env.seed(mail("Unread mail", "m1"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    ui.select(first)
    previews = requests_for(p, "preview")

    p.evaluate("rcmail.command('select-all', 'unread')")
    assert ui.selection() == [str(unread)]
    ui.open_dialog()
    save(ui, "Unread mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()
    p.wait_for_timeout(600)  # as above

    assert previews == []
    assert r"\Seen" not in imap.snapshot("INBOX", new).flags
    assert ui.selection() == [str(new)]


@pytest.mark.parametrize("other", [True, False], ids=["another one", "itself"])
def test_open_message_is_only_ticked_after_a_change(env, ui, other):
    """The message was open. Then the user has ticked and unticked another
    one, or has unticked and ticked the message itself: Roundcube has closed
    the preview, and the message is only ticked."""
    b, c = seed_three(env)[1:]
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)

    ui.select(b)
    for _ in range(2):
        p.wait_for_timeout(600)  # two clicks within 500 ms are a double click
        p.click(row_id(c if other else b) + " td.subject span.fromto", modifiers=["Control"])
    assert ui.selection() == [str(b)]
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()

    assert ui.selection() == []


@pytest.mark.parametrize("before", [True, False], ids=["open before", "opened by it"])
def test_message_is_open_after_compacting(env, ui, before):
    """After "Compact" Roundcube draws the list again and keeps the selection.
    An open message still counts as open then, even if Roundcube takes it for
    a ticked one and closes the preview because the list had lost the focus.
    And a ticked one is open if it was clicked while the request was running:
    the list has the focus again, and Roundcube shows the message now. The
    click alone changed nothing in the selection and so did not open it."""
    b = seed_three(env)[1]
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    sender = row_id(b) + " td.subject span.fromto"

    if before:
        ui.select(b)
        p.evaluate("rcmail.message_list.blur()")  # like a click on the menu
    else:
        p.click(sender, modifiers=["Control"])
        p.wait_for_timeout(600)  # two clicks within 500 ms are a double click
        p.click(sender)  # no blur(): stands for a click during the request
    with p.expect_response(lambda r: action_url("expunge").search(r.url)):
        p.evaluate("rcmail.command('expunge')")
    ui.wait_idle()
    assert p.evaluate("rcmail.message_list.multi_selecting") == before
    if not before:
        ui.wait_preview(b)
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_preview(new)

    assert ui.selection() == [str(new)]


def test_ticked_message_is_not_opened_if_compacting_opens_another(env, ui):
    """The same, but a context menu is open when the list is drawn again:
    Roundcube opens the message of the menu instead of the ticked one."""
    a = env.seed(mail("First mail", "m0"), flags=[r"\Seen"])
    b = env.seed(mail("Unread mail", "m1"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    sender = row_id(b) + " td.subject span.fromto"

    p.click(sender, modifiers=["Control"])
    p.wait_for_timeout(600)  # two clicks within 500 ms are a double click
    p.click(sender)
    open_context_menu(p, a)
    p.evaluate("rcmail.command('expunge')")
    ui.wait_preview(a)
    close_context_menu(p)
    previews = requests_for(p, "preview")
    ui.open_dialog()
    save(ui, "Unread mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()
    p.wait_for_timeout(600)  # Roundcube opens a selected message after 400 ms at the latest

    assert previews == []
    assert r"\Seen" not in imap.snapshot("INBOX", new).flags
    assert ui.selection() == [str(new)]


def test_ticked_message_is_not_opened_after_another_is_gone(env, ui):
    """Another client has deleted one of two ticked messages. Roundcube takes
    it out of the selection without an event. The next one comes when a
    context menu opens, with the preview switched off."""
    a = env.seed(mail("First mail", "m0"), flags=[r"\Seen"])
    b, c = env.seed(mail("Unread mail", "m1")), env.seed(mail("Last mail", "m2"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    check_for_new_mail(ui)  # the first check only takes down the state of the folder
    previews = requests_for(p, "preview")

    for uid in (b, c):
        p.click(row_id(uid) + " td.subject span.fromto", modifiers=["Control"])
    imap.store("INBOX", c, "+FLAGS", [r"\Deleted"])
    imap.conn.expunge()
    check_for_new_mail(ui)
    assert ui.selection() == [str(b)]
    open_context_menu(p, a)
    close_context_menu(p)
    ui.open_dialog()
    save(ui, "Unread mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()
    p.wait_for_timeout(600)  # as above

    assert previews == []
    assert r"\Seen" not in imap.snapshot("INBOX", new).flags
    assert ui.selection() == [str(new)]


def test_ticked_messages_stay_ticked(env, ui):
    """The user has closed the dialog and ticked another message before the
    answer arrives. Both stay ticked, and the one between them does not
    become ticked: Delete would take it as well."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(a)
    ui.open_dialog()
    press_save(ui, "First mail, edited")
    wait()
    close_dialog(p)
    p.click(row_id(c) + " td.subject span.fromto", modifiers=["Control"])
    release()

    assert ui.rows() == [row_id(c), row_id(b), row_id(new)]
    assert sorted(ui.selection()) == sorted(str(x) for x in (c, new))


@pytest.mark.parametrize("ticked", [True, False], ids=["ticked", "open"])
@pytest.mark.parametrize("nth", [0, 1], ids=["first of the thread", "reply"])
def test_message_is_in_sight_after_the_reload(env, ui, nth, ticked):
    """The list comes back at its top and with its threads collapsed, but it
    goes to the edited message. One that was only ticked is not selected,
    that would open it. The keyboard goes there as well: Enter would
    otherwise open the first message of the list."""
    thread = [env.seed(f"thread-{i}.eml", flags=[r"\Seen"]) for i in (1, 2, 3)]
    for i in range(40):  # Roundcube sorts threads by date: these come first
        later = mail(f"Mail {i}", f"m{i}").replace(b"Tue, 05 Mar 2019", b"Fri, 05 Mar 2021")
        env.seed(later, flags=[r"\Seen"])
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    p.evaluate("rcmail.message_list.expand_all()")

    if ticked:
        p.click(row_id(thread[nth]) + " td.subject span.fromto", modifiers=["Control"])
    else:
        ui.select(thread[nth])
    assert p.evaluate("rcmail.message_list.frame.scrollTop") > 500, "nothing to test: no need to scroll"
    ui.open_dialog()
    save(ui, "Edited")
    p.wait_for_selector(row_id(new), state="attached")
    ui.wait_idle()

    # Roundcube scrolls by whole pixels, that can cut off a part of one
    expect(p.locator(row_id(new))).to_be_in_viewport(ratio=0.9)
    assert ui.selection() == ([] if ticked else [str(new)])
    assert "#" + p.evaluate("document.activeElement.closest('tr')?.id") == row_id(new)
    assert p.locator(row_id(thread[2])).is_visible(), "its thread is open"


@pytest.mark.parametrize("threads", [False, True], ids=["flat", "threads"])
def test_open_message_stays_open_after_the_check_for_new_mail(env, ui, threads):
    """For new mail Roundcube draws the list again. If the list gets the
    focus after that, for example because the user marks the message,
    Roundcube takes the open message for one that is only ticked. It is
    still in the preview, and the new version has to be there afterwards."""
    b = env.seed(mail("Middle mail", "m1"), flags=[r"\Seen"])
    imap = env.imap()
    p = ui.login()
    if threads:
        show_threads(ui)

    ui.select(b)
    check_for_new_mail(ui)  # the first check only takes down the state of the folder
    other = env.seed(mail("New mail", "m2"), flags=[r"\Seen"])
    check_for_new_mail(ui)
    p.wait_for_selector(row_id(other))
    p.click("#mailsearchform")  # the list loses the focus and gets it back
    p.evaluate("rcmail.command('mark', 'flagged')")
    assert p.evaluate("rcmail.message_list.multi_selecting"), "nothing to test: the message still counts as open"
    open_context_menu(p, other)  # raises "select" again
    close_context_menu(p)
    new = imap.uidnext("INBOX")

    ui.open_dialog()
    save(ui, "Middle mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_preview(new)

    assert ui.selection() == [str(new)]


def test_edited_message_is_selected_if_none_is(env, ui):
    """The selection was cleared while the answer was awaited: nothing the
    user has chosen stands against the edited message."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()
    p.evaluate("rcmail.message_list.clear_selection()")
    release()
    p.wait_for_selector(row_id(new))  # the reloaded list

    assert ui.selection() == [str(new)]


@pytest.mark.parametrize("closed", [True, False], ids=["closed again", "still open"])
def test_context_menu_opened_during_the_reload(env, ui, closed):
    """The user has not selected the message of the menu, so the edited one
    is selected again. If the menu is still open when the list arrives,
    nothing is selected: Roundcube would show the message of the menu then,
    but Delete would take the edited one."""
    b = seed_three(env)[1]
    unread = env.seed(mail("Unread mail", "m3"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    wait, release = hold_request(p, "list")

    ui.select(b)
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    wait()
    open_context_menu(p, unread)
    if closed:
        close_context_menu(p)
    release()
    if closed:
        ui.wait_preview(new)
        assert r"\Seen" not in imap.snapshot("INBOX", unread).flags
    else:
        p.wait_for_timeout(600)  # as above
        ui.wait_idle()
        close_context_menu(p)

    assert row_id(new) in ui.rows()
    assert ui.selection() == ([str(new)] if closed else [])


@pytest.mark.parametrize("selected", [True, False], ids=["one is selected", "none is selected"])
def test_context_menu_open_when_the_answer_arrives(env, ui, selected):
    """The user has closed the dialog and opened the menu on another message.
    That one is not selected after the reload, this would open it."""
    b = seed_three(env)[1]
    unread = env.seed(mail("Unread mail", "m3"))
    imap = env.imap()
    new = imap.uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    wait_list, release_list = hold_request(p, "list")
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()
    close_dialog(p)
    if not selected:
        p.evaluate("rcmail.message_list.clear_selection()")
    open_context_menu(p, unread)
    release()
    wait_list()
    close_context_menu(p)
    release_list()

    assert row_id(new) in ui.rows()
    assert ui.selection() == [str(new)]
    ui.wait_preview(new)
    assert r"\Seen" not in imap.snapshot("INBOX", unread).flags


@pytest.mark.parametrize("ticked", [False, True], ids=["clicked", "ticked"])
def test_edit_in_a_list_without_preview(env, ui, ticked):
    """Larry and Classic, the skins of Roundcube 1.4, can show the list
    alone. They switch the preview off after the page has been loaded.
    Selecting opens nothing then, so the edited message is selected again
    in any case."""
    b = seed_three(env)[1]
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    p.evaluate("rcmail.env.contentframe = null")

    p.click(row_id(b) + " td.subject span.fromto", modifiers=["Control"] if ticked else [])
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    p.wait_for_selector(row_id(new))
    ui.wait_idle()

    assert ui.selection() == [str(new)]


def test_row_ticked_during_the_reload_is_not_opened(env, ui):
    """Roundcube does not open a message that is only ticked, so it stays
    unread. Selecting it again after the reload would open it."""
    a, b, _ = seed_three(env)
    unread = env.seed(mail("Unread mail", "m3"))
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    p.evaluate("$('#messagelist').addClass('withselection')")  # Elastic's button "Selection"
    wait, release = hold_request(p, "list")

    ui.select(b)
    ui.open_dialog()
    save(ui, "Middle mail, edited")
    wait()
    p.click(row_id(unread) + " td.selection input")
    assert ui.selection() == [str(unread)]
    release()

    assert row_id(new) in ui.rows()
    assert ui.selection() == []


def test_other_message_clicked_during_the_reload_for_another_window(env, ui):
    """The same with the message edited in its own window: the list behind
    it is reloaded in the flat view as well."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    ui.select(b)
    ui.wait_idle()
    win = open_in_window(ui)
    wait, release = hold_request(p, "list")

    ui.open_dialog(win)
    save(ui, "Middle mail, edited", page=win)
    win.wait_for_url(f"**_uid={new}**")
    wait()
    click_message(ui, c)
    release()

    assert sorted(ui.rows()) == sorted(row_id(x) for x in (a, c, new))
    assert ui.selection() == [str(c)]


@pytest.mark.parametrize("other", [True, False], ids=["another one is selected", "none is selected"])
def test_edited_message_is_not_opened_behind_another_window(env, ui, other):
    """The list behind it shows another message or none. The edited one gets
    its new row there, but to select it would open a message nobody has
    clicked."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    ui.select(b)
    ui.wait_idle()
    win = open_in_window(ui)
    if other:
        click_message(ui, c)
    else:
        p.evaluate("rcmail.message_list.clear_selection()")
    wait, release = hold_request(p, "list")

    ui.open_dialog(win)
    save(ui, "Middle mail, edited", page=win)
    win.wait_for_url(f"**_uid={new}**")
    wait()
    release()

    assert sorted(ui.rows()) == sorted(row_id(x) for x in (a, c, new))
    assert ui.selection() == []


def test_other_message_clicked_before_the_answer(env, ui):
    """The user has closed the dialog and clicked another message before the
    answer starts the reload."""
    a, b, c = seed_three(env)
    new = env.imap().uidnext("INBOX")
    p = ui.login()
    show_threads(ui)
    wait, release = hold_request(p, "plugin.edit_subject")

    ui.select(b)
    ui.open_dialog()
    press_save(ui, "Middle mail, edited")
    wait()
    close_dialog(p)
    click_message(ui, c)
    release()
    p.wait_for_selector(row_id(new))  # the reloaded list

    assert sorted(ui.rows()) == sorted(row_id(x) for x in (a, c, new))
    assert ui.selection() == [str(c)]


# -- test case 64 --------------------------------------------------------------

@pytest.mark.parametrize("subject, shown", [
    ("=?utf-8?Q?Rechnung=0A2026?=", "Rechnung 2026"),
    ("=?utf-8?Q?Rechnung=0D=0A2026?=", "Rechnung 2026"),
    ("=?utf-8?Q?Rechnung_2026=0A?=", "Rechnung 2026 "),
    ("=?utf-8?Q?Rechnung=0A2026=0AMai?=", "Rechnung 2026 Mai"),
])
def test_line_break_in_the_old_subject(env, ui, subject, shown):
    """A sender can encode a line break, a text field cannot hold one. With
    1.0.4 the field showed "Rechnung2026", and Enter without any change
    replaced the message."""
    imap = env.imap()
    uid = env.seed(mail(subject, "lb"), flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    new = imap.uidnext("INBOX")
    p = ui.login()
    saves = requests_for(p, "plugin.edit_subject")

    assert ui.subject_text(uid) == shown.rstrip()
    ui.select(uid)
    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == shown
    p.press("#edit-subject-input", "Enter")
    p.wait_for_selector("#edit-subject-input", state="detached")
    assert saves == []
    assert_same_message(before, imap.snapshot("INBOX", uid))

    # stored is what the field shows
    ui.open_dialog()
    p.press("#edit-subject-input", "End")
    p.keyboard.type("(bezahlt)")
    p.press("#edit-subject-input", "Enter")
    p.wait_for_selector(row_id(new))
    assert_replaced(before, imap.snapshot("INBOX", new), shown + "(bezahlt)")


def test_spaces_around_the_old_subject(env, ui):
    """The field shows them, so they can be removed."""
    imap = env.imap()
    uid = env.seed(mail("=?utf-8?Q?_Rechnung_2026_?=", "sp"), flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    new = imap.uidnext("INBOX")
    p = ui.login()

    ui.select(uid)
    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == " Rechnung 2026 "
    save(ui, "Rechnung 2026")
    p.wait_for_selector(row_id(new))
    assert_replaced(before, imap.snapshot("INBOX", new), "Rechnung 2026")


# -- test case 65 --------------------------------------------------------------

def test_no_dialog_while_the_user_types_elsewhere(env, ui):
    """The subject takes a while to load and the user turns to the search.
    With 1.0.4 the dialog took the focus in the middle of the word: the rest
    of it replaced the subject, and Enter saved that."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    before = imap.snapshot("INBOX", uid)
    p = ui.login()
    saves = requests_for(p, "plugin.edit_subject")
    wait, release = hold_request(p, "plugin.edit_subject_load")

    ui.select(uid)
    ui.open_menu()
    p.click("#message-menu a.edit-subject")
    wait()
    p.click("#mailsearchform")
    p.keyboard.type("Quar")
    release()
    p.keyboard.type("terly")

    assert p.input_value("#mailsearchform") == "Quarterly"
    assert p.locator("#edit-subject-input").count() == 0
    p.keyboard.press("Enter")
    p.wait_for_function("rcmail.env.search_request")
    assert saves == []
    assert_same_message(before, imap.snapshot("INBOX", uid))


@pytest.mark.parametrize("field", [
    "<select><option>x</option></select>", "<textarea></textarea>", "<div contenteditable>x</div>",
], ids=["select", "textarea", "contenteditable"])
def test_no_dialog_while_the_user_is_in_another_kind_of_field(env, ui, field):
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    p = ui.login()
    wait, release = hold_request(p, "plugin.edit_subject_load")

    ui.select(uid)
    p.evaluate("rcmail.command('plugin.edit_subject')")
    wait()
    p.evaluate("html => { $(html).appendTo('body').trigger('focus'); }", field)
    release()

    assert p.locator("#edit-subject-input").count() == 0


@pytest.mark.parametrize("focus", ["#mailsearchform", "td.subject", "td.selection input", "body"])
def test_dialog_opens_when_the_user_does_not_type_elsewhere(env, ui, focus):
    """No reason to withhold the dialog: the focus was in the search field
    before the command was called (a plugin for keyboard shortcuts does
    that) and is still there, or it went to something that takes no text."""
    a, b, c = seed_three(env)
    p = ui.login()
    p.evaluate("$('#messagelist').addClass('withselection')")  # Elastic's button "Selection"
    wait, release = hold_request(p, "plugin.edit_subject_load")

    ui.select(a)
    p.click("#mailsearchform")
    p.evaluate("rcmail.command('plugin.edit_subject')")
    wait()
    if focus == "body":
        p.evaluate("document.activeElement.blur()")
    elif focus != "#mailsearchform":
        p.click(f"{row_id(b)} {focus}")
    assert p.evaluate("selector => document.activeElement.matches(selector)", focus)
    release()

    assert p.locator("#edit-subject-input").count() == 1, "no dialog"
    assert p.input_value("#edit-subject-input") == "First mail"


# -- test case 72 --------------------------------------------------------------

@pytest.mark.parametrize("copy_stays, message", [
    pytest.param(True, "The folder now contains both versions of the message.",
                 marks=pytest.mark.expect_errorlog(r"could not delete the original UID", r"both versions exist")),
    pytest.param(False, "The original message could not be removed, so the change was undone.",
                 marks=pytest.mark.expect_errorlog(r"could not delete the original UID")),
], ids=["both versions", "original only"])
def test_list_after_a_failure_shows_what_the_folder_holds(env, ui, copy_stays, message):
    """If neither version can be removed, the user reads that the folder
    contains both: the list has to show them. If only the original cannot,
    the copy is gone again and the list needs no reload."""
    imap = env.imap()
    uid = env.seed("simple.eml", flags=[r"\Seen"])
    copy = imap.uidnext("INBOX")
    env.control(refuse_delete_uids=[uid, copy] if copy_stays else [uid])
    p = ui.login("rc-sim")

    ui.select(uid)
    ui.open_dialog()
    save(ui, "Not completed")
    p.wait_for_selector("#messagestack div.error")
    assert [message in x for x in ui.error_messages()] == [True]

    if copy_stays:
        p.wait_for_selector(row_id(copy))
        assert ui.subject_text(copy) == "Not completed"
    else:
        assert ui.selection() == [str(uid)]
    assert ui.subject_text(uid) == "Quarterly report"
    assert sorted(ui.rows()) == sorted(row_id(x) for x in imap.uids("INBOX"))


def test_pending_selection_is_not_used_in_another_folder(env, ui):
    """The same UID is another message there, and a message that gets
    selected is opened in the preview and thereby marked as read."""
    a = env.seed(mail("Inbox mail", "ia"), flags=[r"\Seen"])
    b = env.seed(mail("Archive mail", "ar"), folder="Archiv")
    assert a == b, "both folders start with the same UID"
    p = ui.login()

    p.evaluate(f"rcmail.edit_subject_remember('{a}')")
    p.click('#mailboxlist a[rel="Archiv"]')
    p.wait_for_function("rcmail.env.mailbox == 'Archiv'")
    ui.wait_idle()
    assert ui.subject_text(b) == "Archive mail"
    assert ui.selection() == []

    # what Roundcube does with a selected message after a short delay
    p.evaluate("rcmail.msglist_get_preview()")
    ui.wait_idle()
    assert r"\Seen" not in env.imap().snapshot("Archiv", b).flags


@pytest.mark.parametrize("name, value", [
    ("mailbox", "Archiv"), ("multifolder_listing", True), ("search_request", "other"), ("action", "show"),
])
def test_pending_selection_belongs_to_one_list(env, ui, name, value):
    """Folder, one folder or several, search, kind of view: each of them
    alone makes it another list."""
    uid = env.seed("simple.eml")
    p = ui.login()
    select_pending = """([id, change]) => {
        const before = Object.assign({}, rcmail.env);
        rcmail.edit_subject_remember(id);
        Object.assign(rcmail.env, change);
        rcmail.edit_subject_select_pending();
        for (const name in change) {
            rcmail.env[name] = before[name];
        }
        return rcmail.message_list.get_selection();
    }"""

    assert p.evaluate(select_pending, [str(uid), {name: value}]) == []
    # in the list it was made for, the message is selected
    assert p.evaluate(select_pending, [str(uid), {}]) == [str(uid)]


def test_no_dialog_with_the_message_of_another_folder(env, ui):
    """Roundcube removes what looks like a tag from the message ID of a
    result from several folders: "1-a<b" arrives as "1-a". The answer names
    the folder it is about. Without that check the dialog opened with the
    message in "a", and saving changed that one."""
    env.seed("simple.eml", flags=[r"\Seen"])  # login() waits for a list with messages
    a = env.seed(mail("Report in a", "a"), folder="a", flags=[r"\Seen"])
    ab = env.seed(mail("Report in a<b", "ab"), folder="a<b", flags=[r"\Seen"])
    assert a == ab, "both folders start with the same UID"
    p = ui.login()
    search(ui, "Report in", scope="all")

    ui.select(f"{a}-a")
    ui.open_dialog()
    assert p.input_value("#edit-subject-input") == "Report in a"
    close_dialog(p)

    wait, release = hold_request(p, "plugin.edit_subject_load")
    p.evaluate("""id => {
        rcmail.message_list.select(id);
        rcmail.command('plugin.edit_subject');
    }""", f"{ab}-a<b")
    wait()
    release()
    assert p.locator("#edit-subject-input").count() == 0
