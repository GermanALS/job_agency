"""CrewAI crew that reviews and revises a candidate profile.

A single "Personal Career coach" agent performs two independent tasks
(review, revise). They are run as separate ad hoc crews rather than one
fixed sequential crew because the LangGraph orchestration in graph.py
decides at runtime how many times to review and when to revise.
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, task

from job_agency.career_coach.schemas import (
    ModelT,
    ProfileReview,
    ProfileRevision,
    parse_structured_output,
)


@CrewBase
class CareerCoachCrew:
    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def career_coach(self) -> Agent:
        return Agent(config=self.agents_config["career_coach"])

    @task
    def review_profile_task(self) -> Task:
        return Task(config=self.tasks_config["review_profile_task"])

    @task
    def revise_profile_task(self) -> Task:
        return Task(config=self.tasks_config["revise_profile_task"])


def _run(task: Task, inputs: dict, model: type[ModelT]) -> ModelT:
    crew = Crew(
        agents=[task.agent], tasks=[task], process=Process.sequential
    )
    output = crew.kickoff(inputs=inputs)
    return parse_structured_output(output.raw, model)


def review_profile(profile_markdown: str, conversation_history: str) -> ProfileReview:
    crew_def = CareerCoachCrew()
    inputs = {
        "profile_markdown": profile_markdown,
        "conversation_history": conversation_history or "(none yet)",
    }
    return _run(crew_def.review_profile_task(), inputs, ProfileReview)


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
    return _run(crew_def.revise_profile_task(), inputs, ProfileRevision)
