"""API-facing snapshot of a coaching session's current state."""

from typing import Literal

from pydantic import BaseModel


class SessionSnapshot(BaseModel):
    session_id: str
    status: Literal["in_progress", "completed"]
    question_count: int
    current_profile: str
    pending_question: str | None = None
    final_profile: str | None = None


def build_snapshot(session_id: str, values: dict, interrupts: tuple = ()) -> SessionSnapshot:
    pending = interrupts[0].value if interrupts else None
    return SessionSnapshot(
        session_id=session_id,
        status=values.get("status", "in_progress"),
        question_count=values.get("question_count", 0),
        current_profile=values.get("original_profile", ""),
        pending_question=pending.get("question") if pending else None,
        final_profile=values.get("final_profile") or None,
    )
