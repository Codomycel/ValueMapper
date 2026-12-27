"""dotnet build/test subprocess wrapper with injectable mock."""
import subprocess
import time
from dataclasses import dataclass, field

# Environment keys safe to pass to dotnet subprocesses.
# This is an allowlist — credentials and secrets are excluded by omission.
# Note: this reduces (but does not eliminate) credential leakage risk.
_SAFE_ENV_KEYS = {
    "PATH", "HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR",
    "DOTNET_ROOT", "DOTNET_CLI_TELEMETRY_OPTOUT", "DOTNET_NOLOGO",
    "NUGET_PACKAGES", "DOTNET_SKIP_FIRST_TIME_EXPERIENCE",
    "SystemRoot", "SYSTEMROOT", "COMSPEC", "windir",
    "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER",
    "USERNAME", "LANG", "LC_ALL", "LC_CTYPE",
    # NuGet resolves its folders from these; without them restore fails with
    # "Value cannot be null. (Parameter 'path1')". APPDATA and LOCALAPPDATA also
    # contain gh configuration, so build and test code can read it: this allowlist
    # keeps token variables out, it is not a sandbox.
    "APPDATA", "LOCALAPPDATA", "ALLUSERSPROFILE", "ProgramData",
    "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
}


def build_clean_env() -> dict:
    """Return an allowlisted environment for subprocess execution."""
    import os
    # Windows upper-cases os.environ keys, so compare case-insensitively.
    safe = {k.upper() for k in _SAFE_ENV_KEYS}
    env = {k: v for k, v in os.environ.items() if k.upper() in safe}
    # A reused MSBuild node keeps the environment it was started with. Without this,
    # nodes started here poison later interactive builds, and vice versa.
    env["MSBUILDDISABLENODEREUSE"] = "1"
    return env


@dataclass
class BuildResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float = 0.0

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0

    def filtered_errors(self) -> list[str]:
        """Return lines that look like build errors or test failures."""
        lines = (self.stdout + "\n" + self.stderr).splitlines()
        return [l for l in lines if any(
            kw in l for kw in ("error ", "Error ", "Failed", "FAILED", "warning NU1903")
        )]


class SubprocessBuildAdapter:
    """Calls dotnet via subprocess. Uses an allowlisted environment."""

    def build(self, worktree_path: str, configuration: str = "Release") -> BuildResult:
        return self._run(
            ["dotnet", "build", "--configuration", configuration, "--no-incremental"],
            worktree_path,
        )

    def test(self, worktree_path: str, configuration: str = "Release") -> BuildResult:
        return self._run(
            ["dotnet", "test", "--configuration", configuration, "--no-build"],
            worktree_path,
        )

    def _run(self, cmd: list, cwd: str) -> BuildResult:
        env = build_clean_env()
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=cwd,
                env=env,
                timeout=600,
            )
            return BuildResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_seconds=time.monotonic() - start,
            )
        except subprocess.TimeoutExpired:
            return BuildResult(exit_code=1, stdout="", stderr="dotnet subprocess timed out")
        except FileNotFoundError:
            return BuildResult(exit_code=1, stdout="", stderr="dotnet not found on PATH")


class MockBuildAdapter:
    """Injectable mock for tests — never calls dotnet."""

    def __init__(
        self,
        build_result: BuildResult | None = None,
        test_result: BuildResult | None = None,
    ):
        self._build = build_result or BuildResult(exit_code=0, stdout="Build succeeded.", stderr="")
        self._test = test_result or BuildResult(exit_code=0, stdout="Passed: 25", stderr="")
        self.build_calls: list[dict] = []
        self.test_calls: list[dict] = []

    def build(self, worktree_path: str, configuration: str = "Release") -> BuildResult:
        self.build_calls.append({"path": worktree_path, "config": configuration})
        return self._build

    def test(self, worktree_path: str, configuration: str = "Release") -> BuildResult:
        self.test_calls.append({"path": worktree_path, "config": configuration})
        return self._test
