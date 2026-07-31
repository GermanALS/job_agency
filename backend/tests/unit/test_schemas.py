import pytest

from job_agency.career_coach.schemas import ProfileReview, parse_structured_output


def test_parse_structured_output_plain_json():
    raw = '{"opportunity_areas": ["a"], "missing_info_questions": [], "is_information_complete": true}'
    result = parse_structured_output(raw, ProfileReview)
    assert result.opportunity_areas == ["a"]
    assert result.is_information_complete is True


def test_parse_structured_output_strips_markdown_fence():
    raw = (
        "Here you go:\n```json\n"
        '{"opportunity_areas": [], "missing_info_questions": ["q1"], '
        '"is_information_complete": false}\n```'
    )
    result = parse_structured_output(raw, ProfileReview)
    assert result.missing_info_questions == ["q1"]
    assert result.is_information_complete is False


def test_parse_structured_output_invalid_json_raises():
    with pytest.raises(ValueError):
        parse_structured_output("not json at all", ProfileReview)
