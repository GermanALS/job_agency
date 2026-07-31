"""Repository functions for the users/sessions/documents tables."""

import sqlite3
import uuid

DEFAULT_USER_EMAIL = "local@job-agency.local"


def get_or_create_default_user(conn: sqlite3.Connection) -> int:
    """Return the id of the single local user, creating it if needed.

    There is no auth system yet, so every session belongs to one local user.
    """
    row = conn.execute(
        "SELECT id FROM users WHERE email = ?", (DEFAULT_USER_EMAIL,)
    ).fetchone()
    if row is not None:
        return row["id"]
    cursor = conn.execute(
        "INSERT INTO users (email) VALUES (?)", (DEFAULT_USER_EMAIL,)
    )
    return cursor.lastrowid


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    session_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO sessions (id, user_id) VALUES (?, ?)", (session_id, user_id)
    )
    return session_id


def get_session(conn: sqlite3.Connection, session_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM sessions WHERE id = ?", (session_id,)
    ).fetchone()


def update_session(
    conn: sqlite3.Connection, session_id: str, *, status: str, review_pass: int, turn: int
) -> None:
    conn.execute(
        "UPDATE sessions SET status = ?, review_pass = ?, turn = ?, "
        "updated_at = datetime('now') WHERE id = ?",
        (status, review_pass, turn, session_id),
    )


def add_document(
    conn: sqlite3.Connection, session_id: str, kind: str, content: str
) -> int:
    cursor = conn.execute(
        "INSERT INTO documents (session_id, kind, content) VALUES (?, ?, ?)",
        (session_id, kind, content),
    )
    return cursor.lastrowid


def get_latest_document(
    conn: sqlite3.Connection, session_id: str, kind: str
) -> str | None:
    row = conn.execute(
        "SELECT content FROM documents WHERE session_id = ? AND kind = ? "
        "ORDER BY id DESC LIMIT 1",
        (session_id, kind),
    ).fetchone()
    return row["content"] if row is not None else None
