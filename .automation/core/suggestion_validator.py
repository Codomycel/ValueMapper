"""Validates and parses raw Claude JSON response into Suggestion objects."""
import json
import re
from dataclasses import dataclass

REQUIRED_FIELDS = {
    "title", "category", "problem", "solution", "user_benefit",
    "evidence", "affected_modules", "priority", "complexity", "acceptance_criteria",
}
VALID_CATEGORIES = {
    "performance", "api_usability", "correctness", "developer_experience", "documentation",
}
VALID_PRIORITIES = {"high", "medium", "low"}
VALID_COMPLEXITIES = {"low", "medium", "high"}
MAX_SUGGESTIONS = 7


class ValidationError(Exception):
    pass


@dataclass
class Suggestion:
    title: str
    category: str
    problem: str
    solution: str
    user_benefit: str
    evidence: list
    affected_modules: list
    priority: str
    complexity: str
    acceptance_criteria: list


def validate_response(raw: str, max_suggestions: int = MAX_SUGGESTIONS) -> list:
    """Parse Claude stdout and return at most max_suggestions validated Suggestion objects."""
    if max_suggestions > MAX_SUGGESTIONS:
        max_suggestions = MAX_SUGGESTIONS

    json_str = _extract_json(raw)
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValidationError(f"Response is not valid JSON: {e}")

    if not isinstance(data, list):
        raise ValidationError("Response must be a JSON array")

    # Cap BEFORE validation so we don't reject valid batches for being too large
    capped = data[:max_suggestions]
    return [_validate_item(i, item) for i, item in enumerate(capped)]


def _extract_json(raw: str) -> str:
    """Extract JSON content from possible markdown code fences."""
    m = re.search(r"```json\s*([\s\S]*?)\s*```", raw, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"```\s*(\[[\s\S]*?\])\s*```", raw)
    if m:
        return m.group(1)
    m = re.search(r"\[[\s\S]*\]", raw)
    if m:
        return m.group(0)
    return raw.strip()


def _validate_item(index: int, item: object) -> Suggestion:
    if not isinstance(item, dict):
        raise ValidationError(f"Suggestion {index} is not a JSON object")

    missing = REQUIRED_FIELDS - set(item.keys())
    if missing:
        raise ValidationError(f"Suggestion {index} missing required fields: {sorted(missing)}")

    if item["priority"] not in VALID_PRIORITIES:
        raise ValidationError(
            f"Suggestion {index}: invalid priority '{item['priority']}' "
            f"(must be one of {sorted(VALID_PRIORITIES)})"
        )
    if item["complexity"] not in VALID_COMPLEXITIES:
        raise ValidationError(
            f"Suggestion {index}: invalid complexity '{item['complexity']}' "
            f"(must be one of {sorted(VALID_COMPLEXITIES)})"
        )
    if item["category"] not in VALID_CATEGORIES:
        raise ValidationError(
            f"Suggestion {index}: invalid category '{item['category']}' "
            f"(must be one of {sorted(VALID_CATEGORIES)})"
        )

    for array_field in ("evidence", "affected_modules", "acceptance_criteria"):
        if not isinstance(item[array_field], list):
            raise ValidationError(
                f"Suggestion {index}: '{array_field}' must be a JSON array"
            )

    return Suggestion(
        title=str(item["title"]),
        category=str(item["category"]),
        problem=str(item["problem"]),
        solution=str(item["solution"]),
        user_benefit=str(item["user_benefit"]),
        evidence=list(item["evidence"]),
        affected_modules=list(item["affected_modules"]),
        priority=str(item["priority"]),
        complexity=str(item["complexity"]),
        acceptance_criteria=list(item["acceptance_criteria"]),
    )
