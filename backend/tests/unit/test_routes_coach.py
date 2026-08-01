import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

import job_agency.career_coach.graph as graph_module
from job_agency.career_coach import service
from job_agency.career_coach.graph import GATE_QUESTION, build_graph
from job_agency.career_coach.schemas import AuditFindings, FrontendTurn, ImprovedProfile
from job_agency.main import app

EMPTY_AUDIT = AuditFindings(
    format_observations=[],
    summary_observations=[],
    experience_observations=[],
    skills_observations=[],
)


def install_fake_graph(audit_fn, frontend_fn, improve_fn) -> None:
    graph_module._default_graph = build_graph(
        audit_fn=audit_fn, frontend_fn=frontend_fn, improve_fn=improve_fn,
        checkpointer=MemorySaver(),
    )


def one_question_then_done(profile, audit, history, asked, max_q):
    if asked == 0:
        return FrontendTurn(done=False, next_question="What's your target role?")
    return FrontendTurn(done=True, qa_summary="asked about target role")


def simple_improve(profile, audit, qa_summary):
    return ImprovedProfile(
        revised_profile_markdown=profile + "\n(improved)", summary_of_changes="polished"
    )


def unreachable_audit(profile):
    raise AssertionError("audit should not run when the user declines")


def unreachable_frontend(profile, audit, history, asked, max_q):
    raise AssertionError("frontend should not run when the user declines")


def unreachable_improve(profile, audit, qa_summary):
    raise AssertionError("improve should not run when the user declines")


def test_declining_finalizes_session_immediately(temp_env):
    install_fake_graph(unreachable_audit, unreachable_frontend, unreachable_improve)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"# Original profile", "text/markdown")},
        )
        assert response.status_code == 200
        body = response.json()
        session_id = body["session_id"]
        assert body["status"] == "in_progress"
        assert body["pending_question"] == GATE_QUESTION

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "no"}
        )
        body = response.json()
        assert body["status"] == "completed"
        assert body["final_profile"] == "# Original profile"

        response = client.get(f"/coach/sessions/{session_id}/download")
        assert response.status_code == 200
        assert response.text == "# Original profile"


def test_full_session_happy_path(temp_env):
    install_fake_graph(lambda profile: EMPTY_AUDIT, one_question_then_done, simple_improve)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"# Original profile", "text/markdown")},
        )
        session_id = response.json()["session_id"]

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "yes"}
        )
        body = response.json()
        assert body["status"] == "in_progress"
        assert body["pending_question"] == "What's your target role?"
        assert body["question_count"] == 0

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "Backend engineer"}
        )
        body = response.json()
        assert body["status"] == "completed"
        assert "(improved)" in body["final_profile"]
        assert body["question_count"] == 1

        response = client.get(f"/coach/sessions/{session_id}")
        assert response.json()["status"] == "completed"

        response = client.get(f"/coach/sessions/{session_id}/download")
        assert response.status_code == 200
        assert "(improved)" in response.text
        assert response.headers["content-type"].startswith("text/markdown")


def test_reply_unknown_session_returns_404(temp_env):
    install_fake_graph(lambda profile: EMPTY_AUDIT, one_question_then_done, simple_improve)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions/does-not-exist/reply", json={"message": "hi"}
        )
        assert response.status_code == 404

        response = client.get("/coach/sessions/does-not-exist")
        assert response.status_code == 404

        response = client.get("/coach/sessions/does-not-exist/download")
        assert response.status_code == 404


def test_retry_after_node_failure_does_not_corrupt_next_question(temp_env):
    """Resending the same message after a mid-flow node failure (e.g.
    frontend_node's LLM call raising after ask_user_node already consumed
    the previous interrupt) must retry cleanly rather than misattributing
    the resent message to whatever question comes next.
    """
    call_count = {"n": 0}

    def flaky_frontend(profile, audit, history, asked, max_q):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return FrontendTurn(done=False, next_question="Question A?")
        if call_count["n"] == 2:
            raise RuntimeError("simulated transient failure")
        return FrontendTurn(done=False, next_question="Question B?")

    install_fake_graph(lambda profile: EMPTY_AUDIT, flaky_frontend, simple_improve)

    snapshot = service.start_session("# Original profile")
    session_id = snapshot.session_id
    snapshot = service.reply_to_session(session_id, "yes")
    assert snapshot.pending_question == "Question A?"

    with pytest.raises(RuntimeError):
        service.reply_to_session(session_id, "Answer A")

    # Client retries by resending the same message it just sent.
    snapshot = service.reply_to_session(session_id, "Answer A")
    assert snapshot.pending_question == "Question B?"


def test_download_before_ready_returns_409(temp_env):
    install_fake_graph(lambda profile: EMPTY_AUDIT, one_question_then_done, simple_improve)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"# Original", "text/markdown")},
        )
        session_id = response.json()["session_id"]

        response = client.get(f"/coach/sessions/{session_id}/download")
        assert response.status_code == 409
