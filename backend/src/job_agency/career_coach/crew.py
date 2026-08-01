"""CrewAI crew implementing the three-agent career coaching pipeline.

Three agents perform three independent tasks (audit, plan a frontend turn,
improve). They are run as separate ad hoc crews rather than one fixed
sequential crew because the LangGraph orchestration in graph.py decides at
runtime how many frontend turns to run before handing off to the improver.
"""

from collections.abc import Callable

from crewai import LLM, Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, task

from job_agency.career_coach.schemas import (
    AuditFindings,
    FrontendTurn,
    ImprovedProfile,
    ModelT,
    parse_structured_output,
)

MAX_GENERATION_ATTEMPTS = 3

# deepseek-v4-flash is a reasoning model: its hidden chain-of-thought and its
# visible output share one 8192-token completion budget. Left at the
# default, reasoning alone can consume 60-80% of that budget on long
# prompts, truncating the visible JSON (the improve task must return an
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
    def career_auditor(self) -> Agent:
        return Agent(config=self.agents_config["career_auditor"], llm=CAREER_COACH_LLM)

    @agent
    def career_frontend(self) -> Agent:
        return Agent(config=self.agents_config["career_frontend"], llm=CAREER_COACH_LLM)

    @agent
    def career_improver(self) -> Agent:
        return Agent(config=self.agents_config["career_improver"], llm=CAREER_COACH_LLM)

    @task
    def audit_profile_task(self) -> Task:
        return Task(config=self.tasks_config["audit_profile_task"])

    @task
    def plan_frontend_turn_task(self) -> Task:
        return Task(config=self.tasks_config["plan_frontend_turn_task"])

    @task
    def improve_profile_task(self) -> Task:
        return Task(config=self.tasks_config["improve_profile_task"])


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


def _format_audit_findings(audit: AuditFindings) -> str:
    sections = (
        ("Format", audit.format_observations),
        ("Summary", audit.summary_observations),
        ("Experience", audit.experience_observations),
        ("Skills", audit.skills_observations),
    )
    lines = []
    for label, observations in sections:
        lines.append(f"{label}:")
        lines.extend(f"- {observation}" for observation in observations)
    return "\n".join(lines)


def audit_profile(profile_markdown: str) -> AuditFindings:
    crew_def = CareerCoachCrew()
    inputs = {"profile_markdown": profile_markdown}
    return _run(crew_def.audit_profile_task, inputs, AuditFindings)


def next_frontend_turn(
    profile_markdown: str,
    audit: AuditFindings,
    conversation_history: str,
    questions_asked: int,
    max_questions: int,
) -> FrontendTurn:
    crew_def = CareerCoachCrew()
    inputs = {
        "profile_markdown": profile_markdown,
        "audit_findings": _format_audit_findings(audit),
        "conversation_history": conversation_history or "(none yet)",
        "questions_asked": questions_asked,
        "max_questions": max_questions,
    }
    return _run(crew_def.plan_frontend_turn_task, inputs, FrontendTurn)


def improve_profile(
    profile_markdown: str, audit: AuditFindings, qa_summary: str
) -> ImprovedProfile:
    crew_def = CareerCoachCrew()
    inputs = {
        "profile_markdown": profile_markdown,
        "audit_findings": _format_audit_findings(audit),
        "qa_summary": qa_summary or "(no additional information gathered)",
    }
    return _run(crew_def.improve_profile_task, inputs, ImprovedProfile)
