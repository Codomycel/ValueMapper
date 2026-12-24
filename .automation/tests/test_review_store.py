"""Tests for review_store — CRUD, fingerprint dedup, invalidation, PR gate."""
import pytest

from core.db import get_connection, init_schema, init_schema_v2, init_schema_v5
from core import review_store


# ── Fixture ───────────────────────────────────────────────────────────────────

@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "rs.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v5(c)
    yield c
    c.close()


# ── save_review / get_review ──────────────────────────────────────────────────

def test_save_and_get_review_round_trip(conn):
    rid = review_store.save_review(conn, "fp01", "high", result="passed", skipped=False)
    row = review_store.get_review(conn, rid)
    assert row is not None
    assert row["review_id"] == rid
    assert row["diff_fingerprint"] == "fp01"
    assert row["risk_level"] == "high"
    assert row["result"] == "passed"
    assert row["skipped"] == 0


def test_get_review_unknown_id_returns_none(conn):
    assert review_store.get_review(conn, "nonexistent") is None


def test_save_skipped_review(conn):
    rid = review_store.save_review(conn, "fpskip", "low", skipped=True)
    row = review_store.get_review(conn, rid)
    assert row["skipped"] == 1
    assert row["result"] is None


# ── get_active_review ─────────────────────────────────────────────────────────

def test_get_active_review_for_passed_result(conn):
    rid = review_store.save_review(conn, "fp_active", "high", result="passed")
    found = review_store.get_active_review(conn, "fp_active")
    assert found is not None
    assert found["review_id"] == rid


def test_get_active_review_for_changes_required(conn):
    rid = review_store.save_review(conn, "fp_cr", "high", result="changes_required",
                                    findings=[{"severity": "major", "file": "x.cs"}])
    found = review_store.get_active_review(conn, "fp_cr")
    assert found is not None
    assert found["review_id"] == rid


def test_get_active_review_for_skipped_returns_row(conn):
    rid = review_store.save_review(conn, "fp_skip2", "low", skipped=True)
    found = review_store.get_active_review(conn, "fp_skip2")
    assert found is not None
    assert found["review_id"] == rid


def test_get_active_review_unknown_fp_returns_none(conn):
    assert review_store.get_active_review(conn, "nope") is None


def test_get_active_review_inconclusive_not_returned(conn):
    """Correction 5: inconclusive reviews must not satisfy the gate."""
    review_store.save_review(conn, "fp_inc", "high", result="inconclusive")
    found = review_store.get_active_review(conn, "fp_inc")
    assert found is None


def test_get_active_review_in_progress_not_returned(conn):
    """In-progress (no result, no skipped) rows are not returned."""
    # Save without result and not skipped → in-progress
    review_store.save_review(conn, "fp_wip", "high")
    # get_active_review excludes rows where completed_at IS NULL
    found = review_store.get_active_review(conn, "fp_wip")
    assert found is None


# ── invalidate_reviews ────────────────────────────────────────────────────────

def test_invalidate_reviews_returns_count(conn):
    review_store.save_review(conn, "fp_inv", "high", result="passed")
    review_store.save_review(conn, "fp_inv", "high", result="changes_required")
    count = review_store.invalidate_reviews(conn, "fp_inv")
    assert count == 2


def test_invalidated_review_not_returned_by_get_active(conn):
    review_store.save_review(conn, "fp_gone", "high", result="passed")
    review_store.invalidate_reviews(conn, "fp_gone")
    found = review_store.get_active_review(conn, "fp_gone")
    assert found is None


def test_invalidate_then_new_review_is_active(conn):
    """After invalidation a new review for the same FP becomes the active one."""
    review_store.save_review(conn, "fp_renew", "high", result="passed")
    review_store.invalidate_reviews(conn, "fp_renew")
    new_id = review_store.save_review(conn, "fp_renew", "high", result="passed")
    found = review_store.get_active_review(conn, "fp_renew")
    assert found is not None
    assert found["review_id"] == new_id


def test_invalidate_unknown_fp_returns_zero(conn):
    count = review_store.invalidate_reviews(conn, "fp_none")
    assert count == 0


# ── complete_review ───────────────────────────────────────────────────────────

def test_complete_review_updates_result(conn):
    # Save in-progress (no result)
    rid = review_store.save_review(conn, "fp_comp", "high")
    review_store.complete_review(conn, rid, result="passed",
                                  findings=[{"severity": "info", "file": "a.cs"}],
                                  diagnostics="all good", turns_used=3)
    row = review_store.get_review(conn, rid)
    assert row["result"] == "passed"
    assert row["turns_used"] == 3
    assert row["completed_at"] is not None
    assert "info" in row["findings"]


# ── PR review gate ────────────────────────────────────────────────────────────

def test_upsert_pr_review_gate_creates_row(conn):
    review_store.upsert_pr_review_gate(conn, "draft-1", "review_pending")
    gate = review_store.get_pr_review_gate(conn, "draft-1")
    assert gate is not None
    assert gate["review_status"] == "review_pending"
    assert gate["review_id"] is None


def test_upsert_pr_review_gate_updates_existing(conn):
    review_store.upsert_pr_review_gate(conn, "draft-2", "review_pending")
    rid = review_store.save_review(conn, "fp_gate", "high", result="passed")
    review_store.upsert_pr_review_gate(conn, "draft-2", "review_passed", rid)
    gate = review_store.get_pr_review_gate(conn, "draft-2")
    assert gate["review_status"] == "review_passed"
    assert gate["review_id"] == rid


def test_upsert_pr_review_gate_invalid_status_raises(conn):
    with pytest.raises(ValueError):
        review_store.upsert_pr_review_gate(conn, "draft-3", "bogus_status")


def test_get_pr_review_gate_unknown_draft_returns_none(conn):
    assert review_store.get_pr_review_gate(conn, "no-draft") is None


# ── init_schema_v5 idempotent ─────────────────────────────────────────────────

def test_init_schema_v5_idempotent(conn):
    # Calling twice should not raise
    init_schema_v5(conn)
    gate = review_store.get_pr_review_gate(conn, "any")
    assert gate is None  # still empty; just checking no error
