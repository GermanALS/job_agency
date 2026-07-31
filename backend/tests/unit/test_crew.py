from types import SimpleNamespace
from unittest.mock import patch

import pytest

from job_agency.career_coach.crew import CoachGenerationError, review_profile
from job_agency.career_coach.schemas import ProfileReview


def _fake_output(raw: str) -> SimpleNamespace:
    return SimpleNamespace(raw=raw)


def test_review_profile_retries_on_invalid_json_then_succeeds():
    valid = (
        '{"opportunity_areas": [], "missing_info_questions": [], '
        '"is_information_complete": true}'
    )
    outputs = iter([_fake_output("not json"), _fake_output(valid)])

    with patch("job_agency.career_coach.crew.Crew") as mock_crew_cls:
        mock_crew_cls.return_value.kickoff.side_effect = lambda inputs: next(outputs)
        result = review_profile("profile text", "")

    assert isinstance(result, ProfileReview)
    assert result.is_information_complete is True
    assert mock_crew_cls.return_value.kickoff.call_count == 2


def test_review_profile_raises_after_exhausting_retries():
    with patch("job_agency.career_coach.crew.Crew") as mock_crew_cls:
        mock_crew_cls.return_value.kickoff.return_value = _fake_output("not json, ever")
        with pytest.raises(CoachGenerationError):
            review_profile("profile text", "")

    assert mock_crew_cls.return_value.kickoff.call_count == 3
