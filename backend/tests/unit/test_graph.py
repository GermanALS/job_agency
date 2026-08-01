import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from job_agency.career_coach.graph import GATE_QUESTION, build_graph, create_initial_state
from job_agency.career_coach.schemas import AuditFindings, FrontendTurn, ImprovedProfile

EMPTY_AUDIT = AuditFindings(
    format_observations=[],
    summary_observations=[],
    experience_observations=[],
    skills_observations=[],
)


def make_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def test_declining_finalizes_unchanged_without_running_any_agent():
    calls = {"audit": 0, "frontend": 0, "improve": 0}

    def fake_audit(profile):
        calls["audit"] += 1
        return EMPTY_AUDIT

    def fake_frontend(profile, audit, history, asked, max_q):
        calls["frontend"] += 1
        return FrontendTurn(done=True, qa_summary="n/a")

    def fake_improve(profile, audit, qa_summary):
        calls["improve"] += 1
        return ImprovedProfile(revised_profile_markdown="SHOULD NOT HAPPEN", summary_of_changes="")

    graph = build_graph(
        audit_fn=fake_audit, frontend_fn=fake_frontend, improve_fn=fake_improve,
        checkpointer=MemorySaver(),
    )
    config = make_config("t1")

    result = graph.invoke(create_initial_state("# Original"), config=config)
    assert result["__interrupt__"][0].value == {"type": "gate", "question": GATE_QUESTION}

    result = graph.invoke(Command(resume="no"), config=config)
    assert not result.get("__interrupt__")
    assert result["status"] == "completed"
    assert result["final_profile"] == "# Original"
    assert calls == {"audit": 0, "frontend": 0, "improve": 0}


def test_accepting_with_no_questions_runs_audit_then_improve():
    def fake_audit(profile):
        return AuditFindings(
            format_observations=["fix header"],
            summary_observations=[],
            experience_observations=[],
            skills_observations=[],
        )

    def fake_frontend(profile, audit, history, asked, max_q):
        assert audit.format_observations == ["fix header"]
        return FrontendTurn(done=True, qa_summary="nothing to ask")

    def fake_improve(profile, audit, qa_summary):
        assert qa_summary == "nothing to ask"
        return ImprovedProfile(
            revised_profile_markdown="# Improved", summary_of_changes="tightened wording"
        )

    graph = build_graph(
        audit_fn=fake_audit, frontend_fn=fake_frontend, improve_fn=fake_improve,
        checkpointer=MemorySaver(),
    )
    config = make_config("t2")

    graph.invoke(create_initial_state("# Original"), config=config)
    result = graph.invoke(Command(resume="yes"), config=config)

    assert not result.get("__interrupt__")
    assert result["status"] == "completed"
    assert result["final_profile"] == "# Improved"


def test_frontend_asks_questions_then_stops_and_improves():
    call_count = {"n": 0}

    def fake_audit(profile):
        return EMPTY_AUDIT

    def fake_frontend(profile, audit, history, asked, max_q):
        call_count["n"] += 1
        if call_count["n"] <= 2:
            return FrontendTurn(done=False, next_question=f"Question {call_count['n']}?")
        return FrontendTurn(done=True, qa_summary="asked 2 questions")

    def fake_improve(profile, audit, qa_summary):
        return ImprovedProfile(revised_profile_markdown="# Improved", summary_of_changes="ok")

    graph = build_graph(
        audit_fn=fake_audit, frontend_fn=fake_frontend, improve_fn=fake_improve,
        checkpointer=MemorySaver(),
    )
    config = make_config("t3")

    graph.invoke(create_initial_state("# Original"), config=config)
    result = graph.invoke(Command(resume="yes"), config=config)
    assert result["__interrupt__"][0].value == {"type": "question", "question": "Question 1?"}

    result = graph.invoke(Command(resume="answer 1"), config=config)
    assert result["__interrupt__"][0].value == {"type": "question", "question": "Question 2?"}
    assert result["question_count"] == 1

    result = graph.invoke(Command(resume="answer 2"), config=config)
    assert not result.get("__interrupt__")
    assert result["question_count"] == 2
    assert result["status"] == "completed"
    assert result["final_profile"] == "# Improved"


def test_question_cap_forces_improve_even_if_frontend_keeps_asking(monkeypatch):
    monkeypatch.setattr("job_agency.career_coach.graph.MAX_FRONTEND_QUESTIONS", 2)

    def fake_audit(profile):
        return EMPTY_AUDIT

    def fake_frontend(profile, audit, history, asked, max_q):
        return FrontendTurn(done=False, next_question="Always another question?")

    def fake_improve(profile, audit, qa_summary):
        return ImprovedProfile(revised_profile_markdown="# Improved", summary_of_changes="ok")

    graph = build_graph(
        audit_fn=fake_audit, frontend_fn=fake_frontend, improve_fn=fake_improve,
        checkpointer=MemorySaver(),
    )
    config = make_config("t4")

    graph.invoke(create_initial_state("# Original"), config=config)
    result = graph.invoke(Command(resume="yes"), config=config)
    result = graph.invoke(Command(resume="a1"), config=config)
    assert result["__interrupt__"][0].value["type"] == "question"

    result = graph.invoke(Command(resume="a2"), config=config)
    assert not result.get("__interrupt__")
    assert result["status"] == "completed"
    assert result["final_profile"] == "# Improved"


def test_recovers_from_improve_failure_on_retry():
    """A node exception (e.g. CoachGenerationError) must not strand a session.

    LangGraph checkpoints after every node that completes, so the state
    right before the failing improve_node call should still be there.
    Re-invoking with no new input resumes from that checkpoint and retries
    improve_node rather than losing the session's progress.
    """
    call_count = {"n": 0}

    def fake_audit(profile):
        return EMPTY_AUDIT

    def fake_frontend(profile, audit, history, asked, max_q):
        return FrontendTurn(done=True, qa_summary="n/a")

    def flaky_improve(profile, audit, qa_summary):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated generation failure")
        return ImprovedProfile(revised_profile_markdown="# Improved", summary_of_changes="ok")

    graph = build_graph(
        audit_fn=fake_audit, frontend_fn=fake_frontend, improve_fn=flaky_improve,
        checkpointer=MemorySaver(),
    )
    config = make_config("t5")

    graph.invoke(create_initial_state("# Original"), config=config)
    with pytest.raises(RuntimeError):
        graph.invoke(Command(resume="yes"), config=config)

    result = graph.invoke(None, config=config)
    assert not result.get("__interrupt__")
    assert result["status"] == "completed"
    assert call_count["n"] == 2
