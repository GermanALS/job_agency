import pytest

from job_agency.career_coach.schemas import AuditFindings, parse_structured_output


def test_parse_structured_output_plain_json():
    raw = (
        '{"format_observations": ["a"], "summary_observations": [], '
        '"experience_observations": [], "skills_observations": []}'
    )
    result = parse_structured_output(raw, AuditFindings)
    assert result.format_observations == ["a"]
    assert result.experience_observations == []


def test_parse_structured_output_strips_markdown_fence():
    raw = (
        "Here you go:\n```json\n"
        '{"format_observations": [], "summary_observations": ["q1"], '
        '"experience_observations": [], "skills_observations": []}\n```'
    )
    result = parse_structured_output(raw, AuditFindings)
    assert result.summary_observations == ["q1"]


def test_parse_structured_output_invalid_json_raises():
    with pytest.raises(ValueError):
        parse_structured_output("not json at all", AuditFindings)
