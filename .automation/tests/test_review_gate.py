"""Tests for is_pr_review_satisfied — Phase 9.1 review gate correction."""
import pytest

from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v5
from core import review_store


# ── Fixture ───────────────────────────────────────────────────────────────────

@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "gate.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v3(c)
    init_schema_v5(c)
    yield c
    c.close()


def _gate(conn, draft_id: str, status: str, review_id: str | None = None):
    review_store.upsert_pr_review_gate(conn, draft_id, status, review_id)


def _skipped_review(conn, fp: str, risk_level: str) -> str:
    return review_store.save_review(conn, fp, risk_level, skipped=True)


def _passed_review(conn, fp: str) -> str:
    return review_store.save_review(conn, fp, "high", result="passed")


# ── No gate row ───────────────────────────────────────────────────────────────

def test_no_gate_row_returns_false(conn):
    assert review_store.is_pr_review_satisfied(conn, "draft-no-gate") is False


# ── review_passed ─────────────────────────────────────────────────────────────

def test_review_passed_gate_returns_true(conn):
    rid = _passed_review(conn, "fp-pass")
    _gate(conn, "d-pass", "review_passed", rid)
    assert review_store.is_pr_review_satisfied(conn, "d-pass") is True


# ── review_pending ────────────────────────────────────────────────────────────

def test_review_pending_gate_returns_false(conn):
    _gate(conn, "d-pend", "review_pending")
    assert review_store.is_pr_review_satisfied(conn, "d-pend") is False


# ── review_changes_required ───────────────────────────────────────────────────

def test_review_changes_required_gate_returns_false(conn):
    _gate(conn, "d-cr", "review_changes_required")
    assert review_store.is_pr_review_satisfied(conn, "d-cr") is False


# ── review_inconclusive ───────────────────────────────────────────────────────

def test_review_inconclusive_gate_returns_false(conn):
    _gate(conn, "d-inc", "review_inconclusive")
    assert review_store.is_pr_review_satisfied(conn, "d-inc") is False


# ── review_skipped + low risk → allow ────────────────────────────────────────

def test_review_skipped_low_risk_returns_true(conn):
    rid = _skipped_review(conn, "fp-low", "low")
    _gate(conn, "d-low", "review_skipped", rid)
    assert review_store.is_pr_review_satisfied(conn, "d-low") is True


def test_review_skipped_medium_risk_returns_true(conn):
    rid = _skipped_review(conn, "fp-med", "medium")
    _gate(conn, "d-med", "review_skipped", rid)
    assert review_store.is_pr_review_satisfied(conn, "d-med") is True


# ── review_skipped + high risk → block (correction 2) ────────────────────────

def test_review_skipped_high_risk_returns_false(conn):
    """High-risk diffs that were skipped must NOT satisfy the PR gate."""
    # Simulate a scenario where a high-risk diff was skipped (e.g., manual override)
    rid = review_store.save_review(conn, "fp-hi", "high", skipped=True)
    _gate(conn, "d-hi", "review_skipped", rid)
    assert review_store.is_pr_review_satisfied(conn, "d-hi") is False


# ── review_skipped but no linked review row ───────────────────────────────────

def test_review_skipped_no_linked_review_returns_false(conn):
    """Gate says skipped but review_id is NULL — cannot verify risk → block."""
    _gate(conn, "d-null", "review_skipped", review_id=None)
    assert review_store.is_pr_review_satisfied(conn, "d-null") is False


def test_review_skipped_dangling_review_id_returns_false(conn):
    """Gate points to a non-existent review_id → block."""
    _gate(conn, "d-dangle", "review_skipped", "nonexistent-id")
    assert review_store.is_pr_review_satisfied(conn, "d-dangle") is False


# ── Full code-reviewer integration: skipped after classify_diff ──────────────

def test_low_risk_review_path_satisfies_gate(conn):
    """Simulate the full run_code_review skipped path: gate ends up satisfied."""
    # save_review for a low-risk skip
    rid = review_store.save_review(conn, "fp-lr", "low", skipped=True)
    review_store.upsert_pr_review_gate(conn, "d-lr", "review_skipped", rid)
    assert review_store.is_pr_review_satisfied(conn, "d-lr") is True


def test_inconclusive_review_path_does_not_satisfy_gate(conn):
    """An inconclusive review leaves the gate in review_pending → not satisfied."""
    rid = review_store.save_review(conn, "fp-ic", "high")
    review_store.complete_review(conn, rid, result="inconclusive")
    review_store.upsert_pr_review_gate(conn, "d-ic", "review_pending", None)
    assert review_store.is_pr_review_satisfied(conn, "d-ic") is False
