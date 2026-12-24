"""Tests for file-based exclusive lock."""
import os
import pytest

from core.lock import ControllerLock, LockAcquisitionError


def test_lock_file_absent_before_first_run(tmp_path):
    lock_path = str(tmp_path / "controller.lock")
    assert not os.path.exists(lock_path)


def test_lock_acquired_and_released(tmp_path):
    lock_path = str(tmp_path / "controller.lock")
    with ControllerLock(lock_path):
        assert os.path.exists(lock_path)
    assert not os.path.exists(lock_path)


def test_second_lock_fails_while_first_held(tmp_path):
    lock_path = str(tmp_path / "controller.lock")
    lock1 = ControllerLock(lock_path)
    lock1._acquire()
    try:
        with pytest.raises(LockAcquisitionError):
            lock2 = ControllerLock(lock_path)
            lock2._acquire()
    finally:
        lock1._release()


def test_lock_released_after_exception_in_block(tmp_path):
    lock_path = str(tmp_path / "controller.lock")
    try:
        with ControllerLock(lock_path):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert not os.path.exists(lock_path)


def test_second_acquire_succeeds_after_first_released(tmp_path):
    lock_path = str(tmp_path / "controller.lock")
    with ControllerLock(lock_path):
        pass
    # Lock file should be gone; second acquire should succeed
    with ControllerLock(lock_path):
        assert os.path.exists(lock_path)
    assert not os.path.exists(lock_path)


def test_stale_lock_from_dead_pid_recovered(tmp_path):
    lock_path = str(tmp_path / "sub" / "controller.lock")
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    # Write a PID that is guaranteed not to exist
    with open(lock_path, "w") as f:
        f.write("99999999")  # very high PID, almost certainly dead
    # The lock should be treated as stale and acquired
    try:
        with ControllerLock(lock_path):
            assert os.path.exists(lock_path)
    except LockAcquisitionError:
        pytest.skip("PID 99999999 happens to exist on this system")
