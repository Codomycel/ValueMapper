"""Tests for suggestion_store: fingerprinting, dedup, persistence."""
import json
import pytest

from core.db import get_connection, init_schema, init_schema_v2
from core.suggestion_store import (
    fingerprint, text_similarity, is_duplicate,
    get_all_fingerprints, get_weekly_suggestion_count,
    get_suggestions_this_week, get_all_suggestion_titles,
    save_suggestions,
)
from core.suggestion_validator import Suggestion

_WEEK = "2024-12-23"
_SESSION = "test-session-001"

_S1 = Suggestion(
    title="Add nullable annotation",
    category="api_usability",
    problem="Parameter is not annotated as nullable",
    solution="Add ? suffix to parameter type",
    user_benefit="No more CS8625 warnings",
    evidence=["ValueMapper.cs:122"],
    affected_modules=["ValueMapper.cs"],
    priority="low",
    complexity="low",
    acceptance_criteria=["Tests pass"],
)
_S2 = Suggestion(
    title="Cache deep mapping expressions",
    category="performance",
    problem="Deep mapping uses reflection on every call",
    solution="Compile and cache a typed delegate",
    user_benefit="Faster deep object mapping",
    evidence=["ValueMapper.cs:939"],
    affected_modules=["ValueMapper.cs"],
    priority="medium",
    complexity="high",
    acceptance_criteria=["Benchmark shows improvement"],
)


@pytest.fixture
def db_conn_v2(tmp_path):
    path = str(tmp_path / "test.db")
    conn = get_connection(path)
    init_schema(conn)
    init_schema_v2(conn)
    yield conn
    conn.close()


# --- fingerprint ---

def test_fingerprint_is_deterministic():
    fp1 = fingerprint("Add nullable annotation", "Parameter is not annotated as nullable")
    fp2 = fingerprint("Add nullable annotation", "Parameter is not annotated as nullable")
    assert fp1 == fp2


def test_fingerprint_is_16_chars():
    fp = fingerprint("Title", "Problem")
    assert len(fp) == 16


def test_fingerprint_case_insensitive():
    fp1 = fingerprint("Add Nullable Annotation", "Parameter Is Not Annotated")
    fp2 = fingerprint("add nullable annotation", "parameter is not annotated")
    assert fp1 == fp2


def test_fingerprint_different_for_different_inputs():
    fp1 = fingerprint("Title A", "Problem A")
    fp2 = fingerprint("Title B", "Problem B")
    assert fp1 != fp2


# --- text_similarity ---

def test_similarity_identical():
    assert text_similarity("fix the bug", "fix the bug") == 1.0


def test_similarity_zero():
    assert text_similarity("fix the bug", "completely unrelated words") < 0.3


def test_similarity_partial():
    s = text_similarity("add nullable annotation to parameter", "annotate parameter as nullable")
    assert 0.1 < s < 1.0


# --- is_duplicate ---

def test_duplicate_by_fingerprint():
    fp = fingerprint(_S1.title, _S1.problem)
    assert is_duplicate(fp, _S1.title, {fp}, [], similarity_threshold=0.7)


def test_duplicate_by_similar_title():
    fp = "0000000000000000"
    # "add nullable annotation to parameter type" shares most tokens with _S1.title
    similar = "Add nullable annotation to parameter type"
    assert is_duplicate(fp, similar, set(), [_S1.title], similarity_threshold=0.4)


def test_not_duplicate_different_title():
    fp = "0000000000000000"
    assert not is_duplicate(fp, "Cache deep mappings", set(), [_S1.title])


# --- persistence ---

def test_save_and_retrieve(db_conn_v2):
    db_conn_v2.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,?,?)",
        (_SESSION, _WEEK, "running", "2024-12-23T10:00:00+05:30"),
    )
    db_conn_v2.commit()
    saved = save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1, _S2])
    assert saved == 2


def test_duplicate_fingerprint_not_reinserted(db_conn_v2):
    db_conn_v2.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,?,?)",
        (_SESSION, _WEEK, "running", "2024-12-23T10:00:00+05:30"),
    )
    db_conn_v2.commit()
    save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1])
    # Same suggestion again — INSERT OR IGNORE should fire
    saved2 = save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1])
    assert saved2 == 0
    assert get_weekly_suggestion_count(db_conn_v2, _WEEK) == 1


def test_get_all_fingerprints(db_conn_v2):
    db_conn_v2.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,?,?)",
        (_SESSION, _WEEK, "running", "2024-12-23T10:00:00+05:30"),
    )
    db_conn_v2.commit()
    save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1, _S2])
    fps = get_all_fingerprints(db_conn_v2)
    assert len(fps) == 2
    assert fingerprint(_S1.title, _S1.problem) in fps


def test_get_weekly_count_different_weeks(db_conn_v2):
    other_week = "2024-12-30"
    db_conn_v2.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,?,?)",
        (_SESSION, _WEEK, "running", "2024-12-23T10:00:00+05:30"),
    )
    db_conn_v2.commit()
    save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1])
    # Count for a different week must be 0
    assert get_weekly_suggestion_count(db_conn_v2, other_week) == 0
    assert get_weekly_suggestion_count(db_conn_v2, _WEEK) == 1


def test_get_all_suggestion_titles(db_conn_v2):
    db_conn_v2.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,?,?)",
        (_SESSION, _WEEK, "running", "2024-12-23T10:00:00+05:30"),
    )
    db_conn_v2.commit()
    save_suggestions(db_conn_v2, _SESSION, _WEEK, [_S1, _S2])
    titles = get_all_suggestion_titles(db_conn_v2)
    assert _S1.title in titles
    assert _S2.title in titles
