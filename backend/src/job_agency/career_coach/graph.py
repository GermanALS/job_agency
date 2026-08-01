"""LangGraph orchestration for the three-agent career coaching pipeline.

Implements the flow described in JA-2: ask the candidate whether they want
their resume improved; if not, finalize it unchanged. If so, audit the
profile once, then let the frontend agent hold a conversation of up to
MAX_FRONTEND_QUESTIONS turns (deciding each turn whether another question
is worth asking), then hand off to the improver agent once to produce the
final resume.
"""

import sqlite3
from typing import Callable

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from job_agency import config
from job_agency.career_coach import crew
from job_agency.career_coach.schemas import AuditFindings, FrontendTurn, ImprovedProfile
from job_agency.career_coach.state import ChatTurn, CoachState
from job_agency.config import MAX_FRONTEND_QUESTIONS

AuditFn = Callable[[str], AuditFindings]
FrontendFn = Callable[[str, AuditFindings, str, int, int], FrontendTurn]
ImproveFn = Callable[[str, AuditFindings, str], ImprovedProfile]

GATE_QUESTION = "Do you want to improve your resume?"


def create_initial_state(original_profile: str) -> CoachState:
    return {
        "original_profile": original_profile,
        "wants_improvement": False,
        "format_observations": [],
        "summary_observations": [],
        "experience_observations": [],
        "skills_observations": [],
        "conversation": [],
        "question_count": 0,
        "pending_question": "",
        "qa_summary": "",
        "status": "in_progress",
        "final_profile": "",
    }


def _format_conversation(conversation: list[ChatTurn]) -> str:
    return "\n".join(f"{turn['role']}: {turn['content']}" for turn in conversation)


def _audit_from_state(state: CoachState) -> AuditFindings:
    return AuditFindings(
        format_observations=state["format_observations"],
        summary_observations=state["summary_observations"],
        experience_observations=state["experience_observations"],
        skills_observations=state["skills_observations"],
    )


def build_graph(
    audit_fn: AuditFn = crew.audit_profile,
    frontend_fn: FrontendFn = crew.next_frontend_turn,
    improve_fn: ImproveFn = crew.improve_profile,
    checkpointer=None,
) -> CompiledStateGraph:
    def gate_node(state: CoachState) -> dict:
        answer = interrupt({"type": "gate", "question": GATE_QUESTION})
        declined = (answer or "").strip().lower().startswith(("no", "n"))
        return {"wants_improvement": not declined}

    def route_after_gate(state: CoachState) -> str:
        return "audit" if state["wants_improvement"] else "finalize_unchanged"

    def audit_node(state: CoachState) -> dict:
        findings = audit_fn(state["original_profile"])
        return {
            "format_observations": findings.format_observations,
            "summary_observations": findings.summary_observations,
            "experience_observations": findings.experience_observations,
            "skills_observations": findings.skills_observations,
        }

    def frontend_node(state: CoachState) -> dict:
        turn = frontend_fn(
            state["original_profile"],
            _audit_from_state(state),
            _format_conversation(state["conversation"]),
            state["question_count"],
            MAX_FRONTEND_QUESTIONS,
        )
        if turn.done or not turn.next_question:
            return {"qa_summary": turn.qa_summary or _format_conversation(state["conversation"])}
        return {"pending_question": turn.next_question}

    def route_after_frontend(state: CoachState) -> str:
        if state["question_count"] >= MAX_FRONTEND_QUESTIONS or state["qa_summary"]:
            return "improve"
        return "ask_user"

    def ask_user_node(state: CoachState) -> dict:
        question = state["pending_question"]
        answer = interrupt({"type": "question", "question": question})
        conversation = state["conversation"] + [
            {"role": "assistant", "content": question},
            {"role": "user", "content": answer},
        ]
        return {"conversation": conversation, "question_count": state["question_count"] + 1}

    def improve_node(state: CoachState) -> dict:
        qa_summary = state["qa_summary"] or _format_conversation(state["conversation"])
        revision = improve_fn(state["original_profile"], _audit_from_state(state), qa_summary)
        return {
            "final_profile": revision.revised_profile_markdown,
            "status": "completed",
        }

    def finalize_unchanged_node(state: CoachState) -> dict:
        return {"final_profile": state["original_profile"], "status": "completed"}

    graph = StateGraph(CoachState)
    graph.add_node("gate", gate_node)
    graph.add_node("audit", audit_node)
    graph.add_node("frontend", frontend_node)
    graph.add_node("ask_user", ask_user_node)
    graph.add_node("improve", improve_node)
    graph.add_node("finalize_unchanged", finalize_unchanged_node)

    graph.add_edge(START, "gate")
    graph.add_conditional_edges(
        "gate", route_after_gate, {"audit": "audit", "finalize_unchanged": "finalize_unchanged"}
    )
    graph.add_edge("audit", "frontend")
    graph.add_conditional_edges(
        "frontend", route_after_frontend, {"ask_user": "ask_user", "improve": "improve"}
    )
    graph.add_edge("ask_user", "frontend")
    graph.add_edge("improve", END)
    graph.add_edge("finalize_unchanged", END)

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
