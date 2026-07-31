"""API-facing snapshot of a coaching session's current state."""

from typing import Literal

from pydantic import BaseModel


class SessionSnapshot(BaseModel):
    session_id: str
    status: Literal["in_progress", "completed"]
    review_pass: int
    turn: int
    current_profile: str
    pending_question: str | None = None
    pending_revision: str | None = None
    pending_summary: str | None = None
    final_profile: str | None = None


def build_snapshot(session_id: str, values: dict, interrupts: tuple = ()) -> SessionSnapshot:
    pending = interrupts[0].value if interrupts else None
    is_question = bool(pending) and pending.get("type") == "question"
    is_confirm = bool(pending) and pending.get("type") == "confirm"
    return SessionSnapshot(
        session_id=session_id,
        status=values.get("status", "in_progress"),
        review_pass=values.get("review_pass", 1),
        turn=values.get("turn", 0),
        current_profile=values.get("current_profile", ""),
        pending_question=pending.get("question") if is_question else None,
        pending_revision=pending.get("revised_profile") if is_confirm else None,
        pending_summary=pending.get("summary") if is_confirm else None,
        final_profile=values.get("final_profile") or None,
    )
