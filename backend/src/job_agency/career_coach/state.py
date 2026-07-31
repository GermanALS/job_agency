"""LangGraph state for the career coach refinement loop."""

from typing import Literal, TypedDict


class ChatTurn(TypedDict):
    role: Literal["assistant", "user"]
    content: str


class CoachState(TypedDict):
    original_profile: str
    current_profile: str
    conversation: list[ChatTurn]
    review_pass: int
    turn: int
    opportunity_areas: list[str]
    pending_questions: list[str]
    is_information_complete: bool
    pending_revision: str
    pending_summary: str
    status: Literal["in_progress", "completed"]
    final_profile: str
