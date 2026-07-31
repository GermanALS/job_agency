"""LangGraph orchestration for the career coach refinement loop.

Implements the loop described in JA-1: review the profile, ask the
candidate for missing information (up to MAX_TURNS_PER_PASS turns per
review pass), revise the profile, let the candidate accept the changes or
keep the current version, and repeat for up to MAX_REVIEW_PASSES full
passes before finalizing.
"""

import sqlite3
from typing import Callable

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from job_agency import config
from job_agency.career_coach import crew
from job_agency.career_coach.schemas import ProfileReview, ProfileRevision
from job_agency.career_coach.state import ChatTurn, CoachState
from job_agency.config import MAX_REVIEW_PASSES, MAX_TURNS_PER_PASS

ReviewFn = Callable[[str, str], ProfileReview]
ReviseFn = Callable[[str, list[str], str], ProfileRevision]


def create_initial_state(original_profile: str) -> CoachState:
    return {
        "original_profile": original_profile,
        "current_profile": original_profile,
        "conversation": [],
        "review_pass": 1,
        "turn": 0,
        "opportunity_areas": [],
        "pending_questions": [],
        "is_information_complete": False,
        "pending_revision": "",
        "pending_summary": "",
        "status": "in_progress",
        "final_profile": "",
    }


def _format_conversation(conversation: list[ChatTurn]) -> str:
    return "\n".join(f"{turn['role']}: {turn['content']}" for turn in conversation)


def build_graph(
    review_fn: ReviewFn = crew.review_profile,
    revise_fn: ReviseFn = crew.revise_profile,
    checkpointer=None,
) -> CompiledStateGraph:
    def review_node(state: CoachState) -> dict:
        review = review_fn(
            state["current_profile"], _format_conversation(state["conversation"])
        )
        return {
            "opportunity_areas": review.opportunity_areas,
            "pending_questions": review.missing_info_questions,
            "is_information_complete": review.is_information_complete,
        }

    def route_after_review(state: CoachState) -> str:
        if state["is_information_complete"]:
            return "revise"
        if state["turn"] >= MAX_TURNS_PER_PASS:
            return "revise"
        if not state["pending_questions"]:
            return "revise"
        return "ask_user"

    def ask_user_node(state: CoachState) -> dict:
        question = state["pending_questions"][0]
        answer = interrupt({"type": "question", "question": question})
        conversation = state["conversation"] + [
            {"role": "assistant", "content": question},
            {"role": "user", "content": answer},
        ]
        return {"conversation": conversation, "turn": state["turn"] + 1}

    def revise_node(state: CoachState) -> dict:
        revision = revise_fn(
            state["current_profile"],
            state["opportunity_areas"],
            _format_conversation(state["conversation"]),
        )
        return {
            "pending_revision": revision.revised_profile_markdown,
            "pending_summary": revision.summary_of_changes,
        }

    def confirm_node(state: CoachState) -> dict:
        decision = interrupt(
            {
                "type": "confirm",
                "revised_profile": state["pending_revision"],
                "summary": state["pending_summary"],
            }
        )
        decision_text = (decision or "").strip().lower()
        rejected = decision_text.startswith(("keep", "reject", "no"))
        current_profile = (
            state["current_profile"] if rejected else state["pending_revision"]
        )
        conversation = state["conversation"] + [
            {
                "role": "assistant",
                "content": (
                    f"Proposed revision (pass {state['review_pass']}): "
                    f"{state['pending_summary']}"
                ),
            },
            {"role": "user", "content": decision},
        ]
        return {
            "current_profile": current_profile,
            "conversation": conversation,
            "review_pass": state["review_pass"] + 1,
            "turn": 0,
            "opportunity_areas": [],
            "pending_questions": [],
            "is_information_complete": False,
        }

    def route_after_confirm(state: CoachState) -> str:
        if state["review_pass"] > MAX_REVIEW_PASSES:
            return "finalize"
        return "review"

    def finalize_node(state: CoachState) -> dict:
        return {"status": "completed", "final_profile": state["current_profile"]}

    graph = StateGraph(CoachState)
    graph.add_node("review", review_node)
    graph.add_node("ask_user", ask_user_node)
    graph.add_node("revise", revise_node)
    graph.add_node("confirm", confirm_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "review")
    graph.add_conditional_edges(
        "review", route_after_review, {"ask_user": "ask_user", "revise": "revise"}
    )
    graph.add_edge("ask_user", "review")
    graph.add_edge("revise", "confirm")
    graph.add_conditional_edges(
        "confirm", route_after_confirm, {"review": "review", "finalize": "finalize"}
    )
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer)


_default_checkpointer: SqliteSaver | None = None
_default_graph: CompiledStateGraph | None = None


def get_default_graph() -> CompiledStateGraph:
    """Return the singleton graph used by the FastAPI app, backed by DB_PATH."""
    global _default_checkpointer, _default_graph
    if _default_graph is None:
        conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _default_checkpointer = SqliteSaver(conn)
        _default_checkpointer.setup()
        _default_graph = build_graph(checkpointer=_default_checkpointer)
    return _default_graph
