"""Claude CLI subprocess adapter with mockable interface."""
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .emergency import check_stop_today


class ClaudeNotInstalledError(Exception):
    pass


class PilotRestrictionError(RuntimeError):
    pass


PILOT_MODEL = "haiku"
IMPL_PILOT_MODEL = "sonnet"
PILOT_MAX_TURNS = 1
PILOT_MAX_CONTEXT_CHARS = 8000
PILOT_MAX_BUDGET_USD = "0.50"
PILOT_TIMEOUT_SECONDS = 300
_PILOT_REQUIRED_FLAGS = (
    "--print", "--model", "--tools", "--restricted", "--strict-mcp-config",
    "--mcp-config", "--disable-slash-commands", "--permission-prompts",
    "--output-format", "--no-session-persistence", "--max-budget-usd",
    "--safe-mode", "--disallowedTools",
)
_PILOT_ENV_STRIP = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GH_TOKEN", "GITHUB_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
)


@dataclass
class ClaudeResult:
    stdout: str
    returncode: int
    error_msg: str = ""
    meta: dict = field(default_factory=dict)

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
        check_stop_today()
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
                encoding="utf-8",
                errors="replace",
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
        except UnicodeEncodeError as e:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg=f"Prompt encoding error: {e}")


def resolve_claude_executable() -> str | None:
    """Absolute path to the Claude CLI: PATH first, then the native Windows install location."""
    found = shutil.which("claude")
    if found:
        return os.path.abspath(found)
    if os.name == "nt":
        candidate = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe")
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return None


def _pilot_env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in _PILOT_ENV_STRIP}


def verify_pilot_cli(exe: str) -> None:
    """Fail closed unless this CLI build documents every flag the pilot relies on."""
    try:
        proc = subprocess.run(
            [exe, "--help"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PilotRestrictionError(f"Cannot read Claude CLI help: {e}")
    text = proc.stdout + proc.stderr
    missing = [f for f in _PILOT_REQUIRED_FLAGS if f not in text]
    if proc.returncode != 0 or missing:
        raise PilotRestrictionError(
            "Claude CLI cannot enforce pilot restrictions; missing flags: "
            + (", ".join(missing) or f"help exited {proc.returncode}")
        )


def verify_subscription_auth(exe: str) -> dict:
    """Require an active claude.ai subscription login. Returns no account identifiers."""
    try:
        proc = subprocess.run(
            [exe, "auth", "status", "--json"],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30, env=_pilot_env(),
        )
        data = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        raise PilotRestrictionError("Claude auth status could not be read")
    if not data.get("loggedIn"):
        raise PilotRestrictionError("Claude is not logged in (run 'claude auth login')")
    if data.get("authMethod") != "claude.ai" or data.get("apiProvider") != "firstParty":
        raise PilotRestrictionError("Claude auth is not a claude.ai subscription; paid API fallback is refused")
    if data.get("subscriptionType") not in ("pro", "max", "team"):
        raise PilotRestrictionError("No recognised Claude subscription type")
    expiry = data.get("loginExpiresAt")
    if expiry:
        expires = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
        if expires <= datetime.now(timezone.utc):
            raise PilotRestrictionError("Claude login has expired (run 'claude auth login')")
    return {"authMethod": data["authMethod"], "subscriptionType": data["subscriptionType"]}


class PilotClaudeAdapter:
    """Single restricted, subscription-only inference call for the suggestion pilot.

    Tools, MCP servers, slash commands and persisted sessions are disabled; the prompt is
    sent via stdin; the working directory is an empty temporary directory outside the repo.
    One invocation per adapter instance; no retries.
    """

    def __init__(self, exe: str, model: str = PILOT_MODEL):
        self.exe = exe
        self.model = model
        self.calls = 0
        self.last_meta: dict = {}

    def invoke(self, prompt: str, model: str, max_turns: int,
               timeout: int = PILOT_TIMEOUT_SECONDS, allowed_tools: list | None = None) -> ClaudeResult:
        if model != self.model:
            raise PilotRestrictionError(f"Pilot model must be '{self.model}', got '{model}'")
        if max_turns != PILOT_MAX_TURNS:
            raise PilotRestrictionError(f"Pilot max_turns must be {PILOT_MAX_TURNS}, got {max_turns}")
        if len(prompt) > PILOT_MAX_CONTEXT_CHARS * 2:
            raise PilotRestrictionError("Pilot prompt exceeds the context budget")
        if self.calls:
            raise PilotRestrictionError("Pilot allows exactly one inference call")
        check_stop_today()
        self.calls += 1

        cmd = [
            self.exe, "--print",
            "--model", self.model,
            "--tools", "",
            "--disallowedTools", "mcp__*",
            "--safe-mode",
            "--restricted",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--disable-slash-commands",
            "--permission-prompts", "none",
            "--no-session-persistence",
            "--max-budget-usd", PILOT_MAX_BUDGET_USD,
            "--output-format", "json",
        ]
        workdir = tempfile.mkdtemp(prefix="vm-pilot-")
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                timeout=timeout, cwd=workdir, env=_pilot_env(),
            )
        except subprocess.TimeoutExpired:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg=f"Pilot invocation timed out after {timeout}s")
        except UnicodeEncodeError as e:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg=f"Prompt encoding error (stdin cp1252→utf-8): {e}")
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg="Pilot response was not JSON; failing closed")
        if proc.returncode != 0 or envelope.get("is_error"):
            return ClaudeResult(stdout="", returncode=proc.returncode or 1,
                                error_msg=str(envelope.get("result", proc.stderr))[:500])
        turns = envelope.get("num_turns")
        if turns is not None and turns > PILOT_MAX_TURNS:
            return ClaudeResult(stdout="", returncode=1,
                                error_msg=f"Pilot used {turns} turns; rejected")
        self.last_meta = {
            "num_turns": turns,
            "duration_ms": envelope.get("duration_ms"),
            "total_cost_usd": envelope.get("total_cost_usd"),
            "usage": envelope.get("usage"),
        }
        return ClaudeResult(stdout=str(envelope.get("result", "")), returncode=0,
                            meta=self.last_meta)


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
