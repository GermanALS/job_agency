"""Glue layer wiring the LangGraph career-coach graph to persistent storage."""

from langgraph.types import Command

from job_agency import config, documents_repo
from job_agency.career_coach.graph import create_initial_state, get_default_graph
from job_agency.career_coach.session_snapshot import SessionSnapshot, build_snapshot
from job_agency.db import get_connection


class SessionNotFoundError(Exception):
    pass


class ProfileNotReadyError(Exception):
    pass


def _graph_config(session_id: str) -> dict:
    return {"configurable": {"thread_id": session_id}}


def _session_dir(session_id: str):
    """Per-session directory under resources/ so concurrent sessions don't collide."""
    return config.RESOURCES_DIR / session_id


def _persist(session_id: str, snapshot: SessionSnapshot) -> None:
    with get_connection() as conn:
        documents_repo.update_session(
            conn,
            session_id,
            status=snapshot.status,
            review_pass=snapshot.review_pass,
            turn=snapshot.turn,
        )
        documents_repo.add_document(conn, session_id, "draft", snapshot.current_profile)
        if snapshot.status == "completed" and snapshot.final_profile:
            documents_repo.add_document(conn, session_id, "final", snapshot.final_profile)
            session_dir = _session_dir(session_id)
            session_dir.mkdir(parents=True, exist_ok=True)
            (session_dir / config.NEW_PROFILE_FILENAME).write_text(
                snapshot.final_profile, encoding="utf-8"
            )


def start_session(original_profile: str) -> SessionSnapshot:
    with get_connection() as conn:
        user_id = documents_repo.get_or_create_default_user(conn)
        session_id = documents_repo.create_session(conn, user_id)
        documents_repo.add_document(conn, session_id, "original", original_profile)

    session_dir = _session_dir(session_id)
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "original_profile.md").write_text(original_profile, encoding="utf-8")

    graph = get_default_graph()
    state = graph.invoke(
        create_initial_state(original_profile), config=_graph_config(session_id)
    )
    snapshot = build_snapshot(session_id, state, state.get("__interrupt__", ()))
    _persist(session_id, snapshot)
    return snapshot


def reply_to_session(session_id: str, message: str) -> SessionSnapshot:
    with get_connection() as conn:
        if documents_repo.get_session(conn, session_id) is None:
            raise SessionNotFoundError(session_id)

    graph = get_default_graph()
    state = graph.invoke(Command(resume=message), config=_graph_config(session_id))
    snapshot = build_snapshot(session_id, state, state.get("__interrupt__", ()))
    _persist(session_id, snapshot)
    return snapshot


def get_snapshot(session_id: str) -> SessionSnapshot:
    with get_connection() as conn:
        if documents_repo.get_session(conn, session_id) is None:
            raise SessionNotFoundError(session_id)

    graph = get_default_graph()
    state_snapshot = graph.get_state(_graph_config(session_id))
    return build_snapshot(session_id, state_snapshot.values, state_snapshot.interrupts)


def get_final_profile(session_id: str) -> str:
    with get_connection() as conn:
        session = documents_repo.get_session(conn, session_id)
        if session is None:
            raise SessionNotFoundError(session_id)
        content = documents_repo.get_latest_document(conn, session_id, "final")
    if content is None:
        raise ProfileNotReadyError(session_id)
    return content
