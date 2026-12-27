"""Shared emergency stop sentinel for the automation controller.

Importable by all shared runners — not just controller.py entry points.
This allows check_emergency_stop() to be called inside ControllerLock,
before each Claude invocation, build, test, commit, push, and GitHub write.
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
# .automation/core/ → .automation/ → .automation/runtime/EMERGENCY_STOP
EMERGENCY_STOP_FILE = os.path.join(os.path.dirname(_HERE), "runtime", "EMERGENCY_STOP")


class EmergencyStopError(RuntimeError):
    """Raised when the emergency sentinel file is present.

    Callers that hold external state (open publications, in-flight git ops)
    must catch this, persist 'interrupted' state for reconciliation, then re-raise.
    """


def check_emergency_stop() -> None:
    """Raise EmergencyStopError if the emergency sentinel exists.

    Call before: AI invocations, retries, builds, tests, git commits,
    git pushes, GitHub issue creation, and GitHub PR creation.
    """
    if os.path.exists(EMERGENCY_STOP_FILE):
        raise EmergencyStopError(
            f"Emergency stop is active (sentinel: {EMERGENCY_STOP_FILE}). "
            "Run 'python controller.py emergency-clear' then "
            "'python controller.py resume' to restart automation."
        )


class StopTodayError(EmergencyStopError):
    """Stop Today is active. Subclasses EmergencyStopError so in-flight work is
    persisted as interrupted by the same handlers."""


def check_stop_today() -> None:
    """Call after taking the lock and before each item, AI call and GitHub write."""
    from .subscription_quota import is_stopped_today
    if is_stopped_today({}):
        raise StopTodayError("Stop Today is active until midnight IST")
