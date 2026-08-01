"""Structured outputs produced by the career coach crew's tasks.

DeepSeek's API does not support OpenAI's native structured-output
("beta.chat.completions.parse") mode, so tasks are instructed via prompt
to reply with raw JSON, which is then validated against these models
instead of relying on CrewAI's provider-native structured outputs.
"""

import json
import re
from typing import TypeVar

from pydantic import BaseModel, Field

ModelT = TypeVar("ModelT", bound=BaseModel)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def parse_structured_output(raw_text: str, model: type[ModelT]) -> ModelT:
    """Parse an LLM's raw text reply into a Pydantic model.

    Strips markdown code fences if present, since models often wrap JSON
    in ```json ... ``` even when asked not to.
    """
    fence_match = _JSON_FENCE_RE.search(raw_text)
    json_text = fence_match.group(1) if fence_match else raw_text
    return model.model_validate(json.loads(json_text))


class AuditFindings(BaseModel):
    format_observations: list[str] = Field(
        description="Up to 3 observations about the resume's format and layout."
    )
    summary_observations: list[str] = Field(
        description="Up to 3 observations about the candidate's experience summary."
    )
    experience_observations: list[str] = Field(
        description="Up to 6 observations about the candidate's work experience."
    )
    skills_observations: list[str] = Field(
        description="Up to 6 observations about the candidate's skills, "
        "knowledge, and education."
    )


class FrontendTurn(BaseModel):
    done: bool = Field(
        description="True if there is nothing more useful to ask the candidate."
    )
    next_question: str | None = Field(
        default=None,
        description="The next question to ask the candidate. Omit when done is true.",
    )
    qa_summary: str | None = Field(
        default=None,
        description="A summary of the questions asked and the answers received so "
        "far in this conversation. Required when done is true, omit otherwise.",
    )


class ImprovedProfile(BaseModel):
    revised_profile_markdown: str = Field(
        description="The full candidate profile, rewritten in markdown, "
        "applying resume best practices."
    )
    summary_of_changes: str = Field(
        description="A short human-readable summary of what changed and why."
    )
