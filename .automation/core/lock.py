"""File-based exclusive lock for concurrent execution protection."""
import os
import sys
import time


class LockAcquisitionError(Exception):
    pass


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
            if self._is_stale():
                try:
                    os.unlink(self._path)
                except FileNotFoundError:
                    pass
                self._acquire()
                return
            raise LockAcquisitionError("concurrent session detected — another controller process is running")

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
                pid = int(f.read().strip())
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
