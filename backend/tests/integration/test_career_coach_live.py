"""End-to-end tests against the real DeepSeek API.

These make live LLM calls (cost + network + non-determinism), so they are
kept to the minimum needed to prove the wiring works: one direct crew
smoke test, and one full session driven through the FastAPI service layer
that relies on the graph's own hard caps (2 review passes x 10 turns) to
guarantee termination regardless of what the model decides to ask.
"""

import os

import pytest

import job_agency.career_coach.graph as graph_module
from job_agency import config
from job_agency.career_coach import service
from job_agency.career_coach.crew import review_profile

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("DEEPSEEK_API_KEY"), reason="requires DEEPSEEK_API_KEY"
    ),
]

SAMPLE_PROFILE = """
# Jane Doe

Software developer with experience in web apps.

## Experience
- Worked at Acme Corp doing backend stuff.
"""


@pytest.fixture(autouse=True)
def reset_default_graph():
    yield
    graph_module._default_graph = None
    graph_module._default_checkpointer = None


def test_review_profile_live_returns_structured_result():
    review = review_profile(SAMPLE_PROFILE, "")
    assert isinstance(review.opportunity_areas, list)
    assert isinstance(review.missing_info_questions, list)
    assert isinstance(review.is_information_complete, bool)


def _generic_answer(_question: str) -> str:
    return (
        "I don't have more specific details beyond what's already in my "
        "profile; please proceed with your best judgment."
    )


def test_full_session_completes_via_real_api(temp_env):
    snapshot = service.start_session(SAMPLE_PROFILE)
    session_id = snapshot.session_id

    max_iterations = 25  # generous margin above the graph's own 2x10 cap
    iterations = 0
    while snapshot.status != "completed" and iterations < max_iterations:
        if snapshot.pending_question:
            reply = _generic_answer(snapshot.pending_question)
        elif snapshot.pending_revision is not None:
            reply = "accept"
        else:
            pytest.fail(f"snapshot has no pending action to resume from: {snapshot}")
        snapshot = service.reply_to_session(session_id, reply)
        iterations += 1

    assert snapshot.status == "completed"
    assert snapshot.final_profile

    session_dir = config.RESOURCES_DIR / session_id
    assert (session_dir / "original_profile.md").read_text(encoding="utf-8") == SAMPLE_PROFILE

    final_file = session_dir / config.NEW_PROFILE_FILENAME
    assert final_file.exists()
    assert final_file.read_text(encoding="utf-8") == snapshot.final_profile
