"""Claude CLI subprocess adapter with mockable interface."""
import shutil
import subprocess
from dataclasses import dataclass, field


class ClaudeNotInstalledError(Exception):
    pass


@dataclass
class ClaudeResult:
    stdout: str
    returncode: int
    error_msg: str = ""

    def is_rate_limited(self, patterns: list = None) -> bool:
        if patterns is None:
            patterns = ["rate limit", "usage limit", "quota exceeded", "token limit"]
        text = (self.stdout + self.error_msg).lower()
        return any(p.lower() in text for p in patterns)

    @property
    def is_success(self) -> bool:
        return self.returncode == 0


class SubprocessClaudeAdapter:
    """Calls the claude CLI via subprocess. Raises ClaudeNotInstalledError if absent."""

    def invoke(self, prompt: str, model: str, max_turns: int) -> ClaudeResult:
        if not shutil.which("claude"):
            raise ClaudeNotInstalledError(
                "Claude CLI ('claude') is not installed or not on PATH. "
                "Install Claude Code CLI before running live feature analysis. "
                "No quota slot was consumed."
            )
        try:
            proc = subprocess.run(
                ["claude", "--model", model, "--max-turns", str(max_turns), "-p", prompt],
                capture_output=True,
                text=True,
                timeout=300,
            )
            return ClaudeResult(
                stdout=proc.stdout,
                returncode=proc.returncode,
                error_msg=proc.stderr,
            )
        except subprocess.TimeoutExpired:
            return ClaudeResult(stdout="", returncode=1, error_msg="Claude invocation timed out")


class MockClaudeAdapter:
    """Injectable mock for tests — never calls the real claude CLI."""

    def __init__(self, response: str = "[]", returncode: int = 0, error_msg: str = ""):
        self.response = response
        self.returncode = returncode
        self.error_msg = error_msg
        self.calls = []

    def invoke(self, prompt: str, model: str, max_turns: int) -> ClaudeResult:
        self.calls.append({"prompt_len": len(prompt), "model": model, "max_turns": max_turns})
        return ClaudeResult(
            stdout=self.response,
            returncode=self.returncode,
            error_msg=self.error_msg,
        )
