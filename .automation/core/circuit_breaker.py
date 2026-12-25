"""Circuit breaker: closed/open state machine."""
import sqlite3

from .quota import _now_ist


class CircuitBreakerOpen(Exception):
    pass


def get_state(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM circuit_breaker WHERE id=1").fetchone()
    return dict(row) if row else {"state": "closed", "failure_count": 0}


def check_open(conn: sqlite3.Connection) -> None:
    """Raise CircuitBreakerOpen if the breaker is open."""
    cb = get_state(conn)
    if cb["state"] == "open":
        raise CircuitBreakerOpen(
            f"Circuit breaker is open (opened_at={cb.get('opened_at')}, "
            f"last_error={cb.get('last_error')}). Run 'reset-circuit-breaker' to continue."
        )


def record_outcome(
    conn: sqlite3.Connection,
    outcome: str,
    rate_limit_patterns: list,
    max_consecutive_failures: int,
    error_msg: str = None,
) -> None:
    cb = get_state(conn)
    now_str = _now_ist().isoformat()

    if outcome == "success":
        conn.execute(
            "UPDATE circuit_breaker SET failure_count=0 WHERE id=1"
        )
        conn.commit()
        return

    is_rate_limit = outcome == "rate_limited" or (
        error_msg
        and any(p.lower() in error_msg.lower() for p in rate_limit_patterns)
    )

    if is_rate_limit:
        conn.execute(
            "UPDATE circuit_breaker SET state='open', opened_at=?, "
            "failure_count=failure_count+1, last_error=? WHERE id=1",
            (now_str, error_msg or "rate_limited"),
        )
    else:
        new_count = cb["failure_count"] + 1
        new_state = "open" if new_count >= max_consecutive_failures else "closed"
        opened_at = now_str if new_state == "open" else cb.get("opened_at")
        conn.execute(
            "UPDATE circuit_breaker SET state=?, failure_count=?, opened_at=?, last_error=? WHERE id=1",
            (new_state, new_count, opened_at, error_msg),
        )

    conn.commit()


def reset(conn: sqlite3.Connection) -> None:
    conn.execute(
        "UPDATE circuit_breaker SET state='closed', failure_count=0, opened_at=NULL, last_error=NULL WHERE id=1"
    )
    conn.commit()
