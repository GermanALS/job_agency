"""CrewAI crew that reviews and revises a candidate profile.

A single "Personal Career coach" agent performs two independent tasks
(review, revise). They are run as separate ad hoc crews rather than one
fixed sequential crew because the LangGraph orchestration in graph.py
decides at runtime how many times to review and when to revise.
"""

from collections.abc import Callable

from crewai import LLM, Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, task

from job_agency.career_coach.schemas import (
    ModelT,
    ProfileReview,
    ProfileRevision,
    parse_structured_output,
)

MAX_GENERATION_ATTEMPTS = 3

# deepseek-v4-flash is a reasoning model: its hidden chain-of-thought and its
# visible output share one 8192-token completion budget. Left at the
# default, reasoning alone can consume 60-80% of that budget on long
# prompts, truncating the visible JSON (the revise task must return an
# entire rewritten resume as one JSON string). reasoning_effort="none" was
# verified against the live API to cut reasoning-token usage roughly in
# half and leave more room for visible output. This can't be expressed in
# agents.yaml (CrewAI's Agent config has no such field, it lives on the LLM
# object), so it's set here instead.
CAREER_COACH_LLM = LLM(model="deepseek/deepseek-v4-flash", reasoning_effort="none")


class CoachGenerationError(Exception):
    """The model failed to return usable output after all retry attempts."""


@CrewBase
class CareerCoachCrew:
    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def career_coach(self) -> Agent:
        return Agent(config=self.agents_config["career_coach"], llm=CAREER_COACH_LLM)

    @task
    def review_profile_task(self) -> Task:
        return Task(config=self.tasks_config["review_profile_task"])

    @task
    def revise_profile_task(self) -> Task:
        return Task(config=self.tasks_config["revise_profile_task"])


def _run(
    task_factory: Callable[[], Task],
    inputs: dict,
    model: type[ModelT],
    max_attempts: int = MAX_GENERATION_ATTEMPTS,
) -> ModelT:
    """Kick off a fresh task up to max_attempts times until its output parses.

    The model's raw text output isn't always valid JSON (e.g. truncated by
    the completion token budget), and neither CrewAI nor LiteLLM retries
    that case since the call itself succeeded from their point of view. A
    fresh Task is built per attempt rather than reusing one, since CrewAI
    tasks aren't meant to be kicked off more than once.
    """
    last_error: Exception | None = None
    for _ in range(max_attempts):
        task = task_factory()
        crew = Crew(agents=[task.agent], tasks=[task], process=Process.sequential)
        output = crew.kickoff(inputs=inputs)
        try:
            return parse_structured_output(output.raw, model)
        except ValueError as exc:
            last_error = exc
    raise CoachGenerationError(
        f"model did not return valid JSON after {max_attempts} attempts"
    ) from last_error


def review_profile(profile_markdown: str, conversation_history: str) -> ProfileReview:
    crew_def = CareerCoachCrew()
    inputs = {
        "profile_markdown": profile_markdown,
        "conversation_history": conversation_history or "(none yet)",
    }
    return _run(crew_def.review_profile_task, inputs, ProfileReview)


def revise_profile(
    profile_markdown: str, opportunity_areas: list[str], conversation_history: str
) -> ProfileRevision:
    crew_def = CareerCoachCrew()
    inputs = {
        "profile_markdown": profile_markdown,
        "opportunity_areas": "\n".join(f"- {area}" for area in opportunity_areas)
        or "(none)",
        "conversation_history": conversation_history or "(none yet)",
    }
    return _run(crew_def.revise_profile_task, inputs, ProfileRevision)
