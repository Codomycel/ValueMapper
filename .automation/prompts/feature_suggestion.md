# ValueMapper Feature Suggestion Analysis

You are analyzing the ValueMapper .NET object mapper library to identify meaningful
improvement opportunities for the development team.

## Repository Context

{context}

## Already Existing Suggestions (do not duplicate these)

{existing_titles}

## Instructions

Analyze the repository context above and generate up to {max_suggestions} feature suggestions.

**Hard constraints — suggestions that violate these will be rejected:**
- Each suggestion must be directly supported by specific evidence in the context above
- Preserve zero runtime dependencies in ValueMapperCore (no NuGet packages)
- Preserve backward compatibility and existing public API method signatures
- Do NOT invent problems — every suggestion must cite observable evidence
- If fewer than {max_suggestions} strong, evidence-backed suggestions exist, return fewer

**Prioritise suggestions that:**
- Improve user value (fewer surprises, better error messages, safer defaults)
- Improve performance on the already-compiled-expression path
- Reduce complexity for callers

## Output Format

Return ONLY a JSON array inside a ```json code fence. No prose before or after the fence.

Each array element must have exactly these keys with the exact types shown:

```json
[
  {
    "title": "concise title of at most 80 characters",
    "category": "one of: performance | api_usability | correctness | developer_experience | documentation",
    "problem": "the specific, observed issue or gap supported by evidence from the context",
    "solution": "the proposed change and high-level implementation direction",
    "user_benefit": "concrete benefit to callers of the ValueMapper public API",
    "evidence": ["file path or line reference or code pattern from the context", "..."],
    "affected_modules": ["relative/path/to/file.cs or file name", "..."],
    "priority": "one of: high | medium | low",
    "complexity": "one of: low | medium | high",
    "acceptance_criteria": ["testable condition 1", "testable condition 2"]
  }
]
```
