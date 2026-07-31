from types import SimpleNamespace
from unittest.mock import patch

import pytest

from job_agency.career_coach.crew import CoachGenerationError, audit_profile
from job_agency.career_coach.schemas import AuditFindings


def _fake_output(raw: str) -> SimpleNamespace:
    return SimpleNamespace(raw=raw)


def test_audit_profile_retries_on_invalid_json_then_succeeds():
    valid = (
        '{"format_observations": [], "summary_observations": [], '
        '"experience_observations": [], "skills_observations": []}'
    )
    outputs = iter([_fake_output("not json"), _fake_output(valid)])

    with patch("job_agency.career_coach.crew.Crew") as mock_crew_cls:
        mock_crew_cls.return_value.kickoff.side_effect = lambda inputs: next(outputs)
        result = audit_profile("profile text")

    assert isinstance(result, AuditFindings)
    assert result.format_observations == []
    assert mock_crew_cls.return_value.kickoff.call_count == 2


def test_audit_profile_raises_after_exhausting_retries():
    with patch("job_agency.career_coach.crew.Crew") as mock_crew_cls:
        mock_crew_cls.return_value.kickoff.return_value = _fake_output("not json, ever")
        with pytest.raises(CoachGenerationError):
            audit_profile("profile text")

    assert mock_crew_cls.return_value.kickoff.call_count == 3
