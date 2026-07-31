import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

import job_agency.career_coach.graph as graph_module
from job_agency.career_coach.graph import build_graph
from job_agency.career_coach.schemas import ProfileReview, ProfileRevision
from job_agency.main import app


@pytest.fixture(autouse=True)
def reset_default_graph():
    yield
    graph_module._default_graph = None
    graph_module._default_checkpointer = None


def install_fake_graph(review_fn, revise_fn) -> None:
    graph_module._default_graph = build_graph(
        review_fn=review_fn, revise_fn=revise_fn, checkpointer=MemorySaver()
    )


def always_complete_review(profile, history):
    return ProfileReview(
        opportunity_areas=["tighten wording"],
        missing_info_questions=[],
        is_information_complete=True,
    )


def simple_revise(profile, areas, history):
    return ProfileRevision(
        revised_profile_markdown=profile + "\n(improved)", summary_of_changes="polished"
    )


def test_full_session_happy_path(temp_env):
    install_fake_graph(always_complete_review, simple_revise)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"# Original profile", "text/markdown")},
        )
        assert response.status_code == 200
        body = response.json()
        session_id = body["session_id"]
        assert body["status"] == "in_progress"
        assert body["pending_summary"] == "polished"
        assert body["review_pass"] == 1

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "accept"}
        )
        body = response.json()
        assert body["status"] == "in_progress"
        assert body["review_pass"] == 2

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "accept"}
        )
        body = response.json()
        assert body["status"] == "completed"
        assert "(improved)" in body["final_profile"]

        response = client.get(f"/coach/sessions/{session_id}")
        assert response.json()["status"] == "completed"

        response = client.get(f"/coach/sessions/{session_id}/download")
        assert response.status_code == 200
        assert "(improved)" in response.text
        assert response.headers["content-type"].startswith("text/markdown")


def test_reject_keeps_profile_across_reply(temp_env):
    install_fake_graph(always_complete_review, simple_revise)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"ORIGINAL", "text/markdown")},
        )
        session_id = response.json()["session_id"]

        response = client.post(
            f"/coach/sessions/{session_id}/reply", json={"message": "keep"}
        )
        assert response.json()["current_profile"] == "ORIGINAL"


def test_reply_unknown_session_returns_404(temp_env):
    install_fake_graph(always_complete_review, simple_revise)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions/does-not-exist/reply", json={"message": "hi"}
        )
        assert response.status_code == 404

        response = client.get("/coach/sessions/does-not-exist")
        assert response.status_code == 404

        response = client.get("/coach/sessions/does-not-exist/download")
        assert response.status_code == 404


def test_download_before_ready_returns_409(temp_env):
    install_fake_graph(always_complete_review, simple_revise)

    with TestClient(app) as client:
        response = client.post(
            "/coach/sessions",
            files={"file": ("profile.md", b"# Original", "text/markdown")},
        )
        session_id = response.json()["session_id"]

        response = client.get(f"/coach/sessions/{session_id}/download")
        assert response.status_code == 409
