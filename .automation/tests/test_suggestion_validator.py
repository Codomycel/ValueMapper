"""Tests for suggestion_validator: JSON parsing, schema enforcement, cap at 7."""
import json
import pytest

from core.suggestion_validator import validate_response, ValidationError, MAX_SUGGESTIONS

_VALID = {
    "title": "Add nullable annotation to ignored parameter",
    "category": "api_usability",
    "problem": "ISet<string> ignoredProperties is declared non-nullable but callers pass null",
    "solution": "Annotate as ISet<string>? in all public overloads",
    "user_benefit": "Eliminates CS8625 warnings for callers using nullable reference types",
    "evidence": ["ValueMapper.cs:122", "ValueMapper.cs:144"],
    "affected_modules": ["ValueMapper/ValueMapperCore/ValueMapper.cs"],
    "priority": "low",
    "complexity": "low",
    "acceptance_criteria": ["No CS8625 warnings after change", "Existing 25 tests still pass"],
}


def _make_response(items):
    return json.dumps(items)


def _make_fenced(items):
    return f"Here are the suggestions:\n```json\n{json.dumps(items)}\n```\nEnd."


def test_valid_single_item():
    result = validate_response(_make_response([_VALID]))
    assert len(result) == 1
    assert result[0].title == _VALID["title"]
    assert result[0].priority == "low"


def test_valid_seven_items():
    items = [{**_VALID, "title": f"Suggestion {i}"} for i in range(7)]
    result = validate_response(_make_response(items))
    assert len(result) == 7


def test_ten_items_capped_at_seven():
    items = [{**_VALID, "title": f"Suggestion {i}"} for i in range(10)]
    result = validate_response(_make_response(items))
    assert len(result) == MAX_SUGGESTIONS  # 7


def test_cap_respects_custom_max():
    items = [{**_VALID, "title": f"Suggestion {i}"} for i in range(10)]
    result = validate_response(_make_response(items), max_suggestions=3)
    assert len(result) == 3


def test_empty_array_returns_empty_list():
    result = validate_response("[]")
    assert result == []


def test_json_in_fenced_block_extracted():
    items = [_VALID]
    result = validate_response(_make_fenced(items))
    assert len(result) == 1
    assert result[0].category == "api_usability"


def test_malformed_json_raises():
    with pytest.raises(ValidationError, match="not valid JSON"):
        validate_response("not json at all")


def test_non_array_raises():
    with pytest.raises(ValidationError, match="must be a JSON array"):
        validate_response(json.dumps({"key": "value"}))


def test_missing_required_field_raises():
    item = {k: v for k, v in _VALID.items() if k != "problem"}
    with pytest.raises(ValidationError, match="missing required fields"):
        validate_response(_make_response([item]))


def test_invalid_priority_raises():
    item = {**_VALID, "priority": "critical"}
    with pytest.raises(ValidationError, match="invalid priority"):
        validate_response(_make_response([item]))


def test_invalid_complexity_raises():
    item = {**_VALID, "complexity": "very_high"}
    with pytest.raises(ValidationError, match="invalid complexity"):
        validate_response(_make_response([item]))


def test_invalid_category_raises():
    item = {**_VALID, "category": "other"}
    with pytest.raises(ValidationError, match="invalid category"):
        validate_response(_make_response([item]))


def test_evidence_not_array_raises():
    item = {**_VALID, "evidence": "not a list"}
    with pytest.raises(ValidationError, match="'evidence' must be a JSON array"):
        validate_response(_make_response([item]))


def test_max_suggestions_cannot_exceed_seven():
    items = [{**_VALID, "title": f"S{i}"} for i in range(10)]
    result = validate_response(_make_response(items), max_suggestions=10)
    assert len(result) == MAX_SUGGESTIONS  # clamped to 7
