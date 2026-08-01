"""LangGraph state for the career coach pipeline."""

from typing import Literal, TypedDict


class ChatTurn(TypedDict):
    role: Literal["assistant", "user"]
    content: str


class CoachState(TypedDict):
    original_profile: str
    wants_improvement: bool
    format_observations: list[str]
    summary_observations: list[str]
    experience_observations: list[str]
    skills_observations: list[str]
    conversation: list[ChatTurn]
    question_count: int
    pending_question: str
    qa_summary: str
    status: Literal["in_progress", "completed"]
    final_profile: str
