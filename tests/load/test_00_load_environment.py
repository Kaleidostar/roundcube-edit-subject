"""The environment of the load tests: what is actually running.

The load tests need more than the other tests: a database that takes many
writers at once, and a folder all accounts share. A run must not pass
because one of them was silently missing.
"""

import uuid

from esenv import RC_VERSION, rc_major_minor
from esload import USERS


def parse_testkit(header):
    return dict(part.strip().split("=", 1) for part in (header or "").split(";") if "=" in part)


def test_running_versions_and_database(users):
    info = parse_testkit(users[0].rc.testkit)
    assert info["rc"] == RC_VERSION
    assert info["php"].startswith("7.4." if rc_major_minor() < (1, 5) else "8.")
    assert info["db"] == "pgsql", "the load tests need PostgreSQL (tests/docker/compose.load.yml)"
    assert info["storage"] == "imap"
    assert info["memory_limit"] == "64M"
    assert len(users) == USERS


def test_all_accounts_share_a_namespace(users):
    first, last = users[0], users[-1]
    typ, data = first.imap.conn.namespace()
    assert typ == "OK" and b'(("Public/" "/"))' in data[0], data

    # a folder one account creates there is open to every other one
    folder = "Public/Env-" + uuid.uuid4().hex[:8]
    first.imap.create(folder)
    for member in (first, last):
        typ, data = member.imap.conn.myrights(folder)
        rights = data[0].split()[-1].decode() if typ == "OK" and data[0] else ""
        assert typ == "OK" and set("lrwstipe") <= set(rights), (member.user, typ, data)
