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

    def invoke(self, prompt: str, model: str, max_turns: int,
               timeout: int = 300, allowed_tools: list | None = None) -> ClaudeResult:
        """
        allowed_tools=None  → no --allowedTools flag (uses Claude defaults)
        allowed_tools=[]    → --allowedTools "" (explicitly disables all tools; read-only review)
        allowed_tools=[...] → --allowedTools "Edit,Write,Bash" (specific list)
        """
        if not shutil.which("claude"):
            raise ClaudeNotInstalledError(
                "Claude CLI ('claude') is not installed or not on PATH. "
                "Install Claude Code CLI before running live feature analysis. "
                "No quota slot was consumed."
            )
        cmd = ["claude", "--model", model, "--max-turns", str(max_turns), "-p", prompt]
        if allowed_tools is not None:
            cmd += ["--allowedTools", ",".join(allowed_tools)]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return ClaudeResult(
                stdout=proc.stdout,
                returncode=proc.returncode,
                error_msg=proc.stderr,
            )
        except subprocess.TimeoutExpired:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg=f"Claude invocation timed out after {timeout}s")


class MockClaudeAdapter:
    """Injectable mock for tests — never calls the real claude CLI."""

    def __init__(self, response: str = "[]", returncode: int = 0, error_msg: str = ""):
        self.response = response
        self.returncode = returncode
        self.error_msg = error_msg
        self.calls = []

    def invoke(self, prompt: str, model: str, max_turns: int,
               timeout: int = 300, allowed_tools: list | None = None) -> ClaudeResult:
        self.calls.append({
            "prompt_len": len(prompt), "model": model, "max_turns": max_turns,
            "timeout": timeout, "allowed_tools": allowed_tools,
        })
        return ClaudeResult(
            stdout=self.response,
            returncode=self.returncode,
            error_msg=self.error_msg,
        )
