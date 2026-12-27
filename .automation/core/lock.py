"""File-based exclusive lock for concurrent execution protection."""
import contextlib
import os
import sys
import time


class LockAcquisitionError(Exception):
    pass


_GRACE_SECONDS = 30


def _age_seconds(path: str) -> float:
    try:
        return time.time() - os.path.getmtime(path)
    except OSError:
        return 0.0


class ControllerLock:
    default_wait_seconds = 0  # the CLI raises this; library callers fail fast
    poll_seconds = 2

    def __init__(self, lock_path: str, wait_seconds: float | None = None):
        self._wait = self.default_wait_seconds if wait_seconds is None else wait_seconds
        self._path = lock_path
        self._acquired = False

    def __enter__(self) -> "ControllerLock":
        deadline = time.monotonic() + self._wait
        while True:
            try:
                self._acquire()
                return self
            except LockAcquisitionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(self.poll_seconds)

    def __exit__(self, *_) -> None:
        self._release()

    def _acquire(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self._path)), exist_ok=True)
        try:
            fd = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            self._acquired = True
        except FileExistsError:
            if self._is_stale() and self._reclaim():
                self._acquire()
                return
            raise LockAcquisitionError("concurrent session detected — another controller process is running")

    def _reclaim(self) -> bool:
        """Remove a dead lock while holding a guard file, so that two waiters
        cannot both unlink and then delete each other's fresh lock."""
        guard = self._path + ".reclaim"
        try:
            os.close(os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            if _age_seconds(guard) > _GRACE_SECONDS:  # its owner died
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(guard)
            return False
        try:
            if not self._is_stale():  # re-check: someone may have just taken it
                return False
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self._path)
            return True
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(guard)

    def _release(self) -> None:
        if self._acquired:
            try:
                os.unlink(self._path)
            except FileNotFoundError:
                pass
            self._acquired = False

    def _is_stale(self) -> bool:
        try:
            with open(self._path) as f:
                text = f.read().strip()
            if not text:
                # Created but PID not written yet: only an old empty file is dead.
                return _age_seconds(self._path) > _GRACE_SECONDS
            pid = int(text)
        except (ValueError, FileNotFoundError):
            return True

        if pid == os.getpid():
            # Same process trying to re-acquire — not stale, it's us
            return False

        if sys.platform == "win32":
            return _pid_dead_windows(pid)
        return _pid_dead_posix(pid)


def _pid_dead_posix(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return False  # process exists
    except ProcessLookupError:
        return True
    except PermissionError:
        return False  # exists, can't signal


def _pid_dead_windows(pid: int) -> bool:
    try:
        import ctypes
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            return True
        # Wait 0ms — returns WAIT_OBJECT_0 (0) if process has exited
        result = ctypes.windll.kernel32.WaitForSingleObject(handle, 0)
        ctypes.windll.kernel32.CloseHandle(handle)
        return result == 0  # 0 = WAIT_OBJECT_0 = process exited
    except Exception:
        return False
