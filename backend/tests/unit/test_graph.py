import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from job_agency.career_coach.graph import build_graph, create_initial_state
from job_agency.career_coach.schemas import ProfileReview, ProfileRevision


def make_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def test_complete_info_skips_questions_and_finishes_after_two_passes():
    review_calls = []

    def fake_review(profile, history):
        review_calls.append(profile)
        return ProfileReview(
            opportunity_areas=["a"], missing_info_questions=[], is_information_complete=True
        )

    def fake_revise(profile, areas, history):
        return ProfileRevision(
            revised_profile_markdown=profile + "\n(revised)",
            summary_of_changes="tightened wording",
        )

    graph = build_graph(review_fn=fake_review, revise_fn=fake_revise, checkpointer=MemorySaver())
    config = make_config("t1")

    result = graph.invoke(create_initial_state("# Original"), config=config)
    assert result["__interrupt__"][0].value["type"] == "confirm"

    result = graph.invoke(Command(resume="accept"), config=config)
    assert result["__interrupt__"][0].value["type"] == "confirm"

    result = graph.invoke(Command(resume="accept"), config=config)
    assert not result.get("__interrupt__")
    assert result["status"] == "completed"
    assert result["review_pass"] == 3
    assert len(review_calls) == 2
    assert "(revised)" in result["final_profile"]


def test_missing_info_asks_question_then_proceeds():
    call_count = {"n": 0}

    def fake_review(profile, history):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return ProfileReview(
                opportunity_areas=[],
                missing_info_questions=["What role?"],
                is_information_complete=False,
            )
        return ProfileReview(
            opportunity_areas=[], missing_info_questions=[], is_information_complete=True
        )

    def fake_revise(profile, areas, history):
        return ProfileRevision(revised_profile_markdown=profile, summary_of_changes="ok")

    graph = build_graph(review_fn=fake_review, revise_fn=fake_revise, checkpointer=MemorySaver())
    config = make_config("t2")

    result = graph.invoke(create_initial_state("# Original"), config=config)
    interrupt_payload = result["__interrupt__"][0].value
    assert interrupt_payload == {"type": "question", "question": "What role?"}

    result = graph.invoke(Command(resume="Backend engineer"), config=config)
    assert result["__interrupt__"][0].value["type"] == "confirm"
    assert result["turn"] == 1


def test_turn_limit_forces_revision_when_info_never_complete():
    def fake_review(profile, history):
        return ProfileReview(
            opportunity_areas=[], missing_info_questions=["Q?"], is_information_complete=False
        )

    def fake_revise(profile, areas, history):
        return ProfileRevision(revised_profile_markdown=profile, summary_of_changes="ok")

    graph = build_graph(review_fn=fake_review, revise_fn=fake_revise, checkpointer=MemorySaver())
    config = make_config("t3")

    result = graph.invoke(create_initial_state("# Original"), config=config)
    for _ in range(10):
        assert result["__interrupt__"][0].value["type"] == "question"
        result = graph.invoke(Command(resume="some answer"), config=config)

    assert result["__interrupt__"][0].value["type"] == "confirm"


def test_reject_keeps_current_profile():
    def fake_review(profile, history):
        return ProfileReview(
            opportunity_areas=[], missing_info_questions=[], is_information_complete=True
        )

    def fake_revise(profile, areas, history):
        return ProfileRevision(
            revised_profile_markdown="CHANGED", summary_of_changes="changed everything"
        )

    graph = build_graph(review_fn=fake_review, revise_fn=fake_revise, checkpointer=MemorySaver())
    config = make_config("t4")

    graph.invoke(create_initial_state("ORIGINAL"), config=config)
    result = graph.invoke(Command(resume="keep"), config=config)
    assert result["current_profile"] == "ORIGINAL"

    result = graph.invoke(Command(resume="keep"), config=config)
    assert result["status"] == "completed"
    assert result["final_profile"] == "ORIGINAL"


def test_recovers_from_revise_failure_on_retry():
    """A node exception (e.g. CoachGenerationError) must not strand a session.

    LangGraph checkpoints after every node that completes, so the state
    right before the failing revise_node call should still be there.
    Re-invoking with no new input (nothing is paused at an interrupt, so
    there's no resume value to give) should resume from that checkpoint and
    retry revise_node rather than losing the session's progress.
    """
    call_count = {"n": 0}

    def fake_review(profile, history):
        return ProfileReview(
            opportunity_areas=["a"], missing_info_questions=[], is_information_complete=True
        )

    def flaky_revise(profile, areas, history):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated generation failure")
        return ProfileRevision(
            revised_profile_markdown=profile + "\n(revised)", summary_of_changes="ok"
        )

    graph = build_graph(review_fn=fake_review, revise_fn=flaky_revise, checkpointer=MemorySaver())
    config = make_config("t5")

    with pytest.raises(RuntimeError):
        graph.invoke(create_initial_state("# Original"), config=config)

    result = graph.invoke(None, config=config)
    assert result["__interrupt__"][0].value["type"] == "confirm"
    assert call_count["n"] == 2
