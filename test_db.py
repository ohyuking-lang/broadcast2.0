"""Automated tests for the MongoDB database layer (database/db.py).

Run with:  python -m pytest test_db.py -v
Or plain:  python test_db.py

Uses mongomock to simulate a MongoDB server, so no real DB is required.
Install test deps with:  pip install mongomock pytest
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# mongomock provides an in-memory MongoDB-compatible client.
import mongomock  # type: ignore

import database.db as db


def setup_module(module):
    # Inject a mock client so init_db() does not touch a real server.
    client = mongomock.MongoClient()
    db.init_db(client=client)


def test_init_db_creates_indexes():
    # The users & assistants collections should exist after init.
    assert db._users is not None
    assert db._assistants is not None


def test_add_and_get_users():
    db.add_user(111, "alice", "Alice", "A")
    db.add_user(222, "bob", "Bob", "B")
    users = db.get_all_users()
    assert 111 in users
    assert 222 in users
    assert db.get_user_count() == 2


def test_add_user_is_idempotent():
    # Adding the same user again must not create a duplicate.
    db.add_user(111, "alice2", "Alice", "A")
    assert db.get_user_count() == 2
    assert db.get_all_users().count(111) == 1


def test_remove_user():
    db.add_user(333, "carol", "Carol", "C")
    assert 333 in db.get_all_users()
    db.remove_user(333)
    assert 333 not in db.get_all_users()
    assert db.get_user_count() == 2


def test_add_assistant_and_replace():
    db.add_assistant(111, 12345, "hash_a", "sess_a")
    assistants = db.get_all_assistants()
    assert len(assistants) == 1
    a = assistants[0]
    assert a["user_id"] == 111
    assert a["api_id"] == 12345
    assert a["api_hash"] == "hash_a"
    assert a["session_string"] == "sess_a"
    assert a["auto_reply_message"] is None
    assert "id" in a

    # Re-adding the same user_id must REPLACE, not duplicate.
    db.add_assistant(111, 99999, "hash_b", "sess_b")
    assistants = db.get_all_assistants()
    assert len(assistants) == 1
    assert assistants[0]["api_id"] == 99999


def test_set_assistant_auto_reply():
    db.add_assistant(222, 54321, "hash_x", "sess_x")
    db.set_assistant_auto_reply(222, "Hello there!")
    a = next(x for x in db.get_all_assistants() if x["user_id"] == 222)
    assert a["auto_reply_message"] == "Hello there!"


def test_get_all_assistants():
    db.add_assistant(444, 111, "h1", "s1")
    db.add_assistant(555, 222, "h2", "s2")
    ids = sorted(a["user_id"] for a in db.get_all_assistants())
    assert ids == [111, 222, 444, 555]


def test_remove_assistant():
    db.add_assistant(666, 333, "h3", "s3")
    assert any(a["user_id"] == 666 for a in db.get_all_assistants())
    db.remove_assistant(666)
    assert not any(a["user_id"] == 666 for a in db.get_all_assistants())


if __name__ == "__main__":
    setup_module(None)
    test_init_db_creates_indexes()
    test_add_and_get_users()
    test_add_user_is_idempotent()
    test_remove_user()
    test_add_assistant_and_replace()
    test_set_assistant_auto_reply()
    test_get_all_assistants()
    test_remove_assistant()
    print("All database tests passed ✅")
