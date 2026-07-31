import sqlite3

import pytest

from job_agency import documents_repo
from job_agency.db import SCHEMA


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    yield connection
    connection.close()


def test_get_or_create_default_user_is_idempotent(conn):
    user_id = documents_repo.get_or_create_default_user(conn)
    again = documents_repo.get_or_create_default_user(conn)
    assert user_id == again


def test_create_session_links_to_user(conn):
    user_id = documents_repo.get_or_create_default_user(conn)
    session_id = documents_repo.create_session(conn, user_id)

    session = documents_repo.get_session(conn, session_id)
    assert session["user_id"] == user_id
    assert session["status"] == "in_progress"
    assert session["review_pass"] == 1
    assert session["turn"] == 0


def test_update_session_sets_all_fields(conn):
    user_id = documents_repo.get_or_create_default_user(conn)
    session_id = documents_repo.create_session(conn, user_id)

    documents_repo.update_session(
        conn, session_id, status="completed", review_pass=2, turn=3
    )
    session = documents_repo.get_session(conn, session_id)
    assert session["status"] == "completed"
    assert session["review_pass"] == 2
    assert session["turn"] == 3


def test_add_and_get_latest_document(conn):
    user_id = documents_repo.get_or_create_default_user(conn)
    session_id = documents_repo.create_session(conn, user_id)

    documents_repo.add_document(conn, session_id, "original", "v1")
    documents_repo.add_document(conn, session_id, "draft", "v2")
    documents_repo.add_document(conn, session_id, "draft", "v3")

    assert documents_repo.get_latest_document(conn, session_id, "original") == "v1"
    assert documents_repo.get_latest_document(conn, session_id, "draft") == "v3"
    assert documents_repo.get_latest_document(conn, session_id, "final") is None
