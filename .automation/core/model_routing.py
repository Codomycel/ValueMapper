"""Model choice for implementation calls. Stage routing is fixed elsewhere
(suggestions: haiku; review: sonnet); only implementation can escalate."""


def select_impl_model(task: dict, previous_review: dict | None, impl_cfg: dict) -> tuple[str, str]:
    """Return (cli_alias, justification).

    Sonnet unless opus escalation is explicitly enabled AND the task is high-risk AND
    a previous Sonnet patch for it was already rejected by review.
    """
    rejected = bool(previous_review) and previous_review.get("result") == "changes_required"
    if impl_cfg.get("allow_opus_escalation", False) and task.get("risk_level") == "high" and rejected:
        return "opus", "high-risk task whose sonnet patch was rejected by review"
    return "sonnet", "default implementation model"
