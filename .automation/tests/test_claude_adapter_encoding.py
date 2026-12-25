"""Regression tests for Unicode encoding in Claude subprocess adapters.

Root cause: subprocess.run with text=True but no explicit encoding falls back
to the Windows system codepage (cp1252), which cannot encode characters like
≥, ≤, →, or any non-Latin-1 Unicode. All Claude adapter subprocess calls must
explicitly pass encoding="utf-8".
"""
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.claude_adapter import (
    MockClaudeAdapter,
    PilotClaudeAdapter,
    SubprocessClaudeAdapter,
    PILOT_MAX_TURNS,
    PILOT_MODEL,
)


UNICODE_PROMPT = (
    "Compare counts: items ≥ 200 use Parallel.For; items ≤ 10 use a loop. "
    "Arrow: → ; Em-dash: — ; Euro: € ; Chinese: 你好 ; Greek: αβγ."
)


def _make_pilot_success_envelope(text: str = "ok") -> str:
    return json.dumps({
        "result": text,
        "is_error": False,
        "num_turns": 1,
        "duration_ms": 100,
        "total_cost_usd": 0.001,
        "usage": {},
    })


class TestSubprocessAdapterEncoding(unittest.TestCase):
    def test_subprocess_adapter_passes_utf8_encoding(self):
        """SubprocessClaudeAdapter must pass encoding='utf-8' to subprocess.run."""
        with patch("core.claude_adapter.shutil.which", return_value="/usr/bin/claude"), \
             patch("core.claude_adapter.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                stdout="response text", stderr="", returncode=0
            )
            adapter = SubprocessClaudeAdapter()
            result = adapter.invoke(
                prompt=UNICODE_PROMPT, model="haiku", max_turns=1, timeout=10
            )
            call_kwargs = mock_run.call_args[1]
            self.assertEqual(call_kwargs.get("encoding"), "utf-8",
                             "encoding='utf-8' must be passed to subprocess.run")
            self.assertEqual(call_kwargs.get("errors"), "replace",
                             "errors='replace' must be passed to subprocess.run")
            self.assertTrue(result.is_success)

    def test_subprocess_adapter_unicode_in_prompt_does_not_raise(self):
        """Unicode characters in the prompt must not cause UnicodeEncodeError."""
        with patch("core.claude_adapter.shutil.which", return_value="/usr/bin/claude"), \
             patch("core.claude_adapter.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(stdout="ok", stderr="", returncode=0)
            adapter = SubprocessClaudeAdapter()
            # Must not raise even with ≥, ≤, →, 你好
            try:
                adapter.invoke(prompt=UNICODE_PROMPT, model="haiku", max_turns=1)
            except UnicodeEncodeError as e:
                self.fail(f"UnicodeEncodeError raised for Unicode prompt: {e}")

    def test_subprocess_adapter_handles_encode_error_gracefully(self):
        """If subprocess.run raises UnicodeEncodeError, adapter returns a failed result."""
        with patch("core.claude_adapter.shutil.which", return_value="/usr/bin/claude"), \
             patch("core.claude_adapter.subprocess.run",
                   side_effect=UnicodeEncodeError("cp1252", "≥", 0, 1, "ordinal not in range")):
            adapter = SubprocessClaudeAdapter()
            result = adapter.invoke(prompt="≥ test", model="haiku", max_turns=1)
            self.assertFalse(result.is_success)
            self.assertIn("encoding", result.error_msg.lower())


class TestPilotAdapterEncoding(unittest.TestCase):
    def _make_proc(self, stdout: str = None, returncode: int = 0, stderr: str = ""):
        if stdout is None:
            stdout = _make_pilot_success_envelope()
        return MagicMock(stdout=stdout, stderr=stderr, returncode=returncode)

    def test_pilot_adapter_passes_utf8_encoding(self):
        """PilotClaudeAdapter must pass encoding='utf-8' to subprocess.run."""
        with patch("core.claude_adapter.tempfile.mkdtemp", return_value="/tmp/wt"), \
             patch("core.claude_adapter.shutil.rmtree"), \
             patch("core.claude_adapter.subprocess.run") as mock_run:
            mock_run.return_value = self._make_proc()
            adapter = PilotClaudeAdapter(exe="/usr/bin/claude", model=PILOT_MODEL)
            adapter.invoke(prompt="hello", model=PILOT_MODEL, max_turns=PILOT_MAX_TURNS)
            call_kwargs = mock_run.call_args[1]
            self.assertEqual(call_kwargs.get("encoding"), "utf-8",
                             "encoding='utf-8' must be passed to PilotClaudeAdapter subprocess.run")
            self.assertEqual(call_kwargs.get("errors"), "replace")

    def test_pilot_adapter_unicode_prompt_preserved(self):
        """Unicode characters in the prompt must be passed through to subprocess without corruption."""
        captured_input = []
        def capture_run(*args, **kwargs):
            captured_input.append(kwargs.get("input", ""))
            return self._make_proc()

        with patch("core.claude_adapter.tempfile.mkdtemp", return_value="/tmp/wt"), \
             patch("core.claude_adapter.shutil.rmtree"), \
             patch("core.claude_adapter.subprocess.run", side_effect=capture_run):
            adapter = PilotClaudeAdapter(exe="/usr/bin/claude", model=PILOT_MODEL)
            adapter.invoke(
                prompt=UNICODE_PROMPT, model=PILOT_MODEL, max_turns=PILOT_MAX_TURNS
            )
            self.assertEqual(len(captured_input), 1)
            self.assertIn("≥", captured_input[0])
            self.assertIn("≤", captured_input[0])
            self.assertIn("→", captured_input[0])

    def test_pilot_adapter_handles_encode_error_gracefully(self):
        """PilotClaudeAdapter returns a failed result if subprocess raises UnicodeEncodeError."""
        with patch("core.claude_adapter.tempfile.mkdtemp", return_value="/tmp/wt"), \
             patch("core.claude_adapter.shutil.rmtree"), \
             patch("core.claude_adapter.subprocess.run",
                   side_effect=UnicodeEncodeError("cp1252", "≥", 0, 1, "ordinal not in range")):
            adapter = PilotClaudeAdapter(exe="/usr/bin/claude", model=PILOT_MODEL)
            result = adapter.invoke(
                prompt="≥ test", model=PILOT_MODEL, max_turns=PILOT_MAX_TURNS
            )
            self.assertFalse(result.is_success)
            self.assertIn("encoding", result.error_msg.lower())

    def test_pilot_adapter_geq_leq_in_prompt(self):
        """Specific regression: ≥ and ≤ characters must not cause cp1252 encoding failure."""
        boundary_prompt = "MapList uses Parallel.For for collections ≥ 200 items (max ≤ 8 threads)."
        with patch("core.claude_adapter.tempfile.mkdtemp", return_value="/tmp/wt"), \
             patch("core.claude_adapter.shutil.rmtree"), \
             patch("core.claude_adapter.subprocess.run") as mock_run:
            mock_run.return_value = self._make_proc()
            adapter = PilotClaudeAdapter(exe="/usr/bin/claude", model=PILOT_MODEL)
            result = adapter.invoke(
                prompt=boundary_prompt, model=PILOT_MODEL, max_turns=PILOT_MAX_TURNS
            )
            # With encoding='utf-8', this must succeed; cp1252 would fail here
            self.assertTrue(result.is_success,
                            f"Expected success with ≥/≤ in prompt, got: {result.error_msg}")


class TestMockAdapterUnicode(unittest.TestCase):
    def test_mock_adapter_accepts_unicode_prompt(self):
        """MockClaudeAdapter must accept and record Unicode prompts without error."""
        adapter = MockClaudeAdapter(response="ok")
        result = adapter.invoke(
            prompt=UNICODE_PROMPT, model="haiku", max_turns=1
        )
        self.assertTrue(result.is_success)
        self.assertEqual(len(adapter.calls), 1)
        # Prompt length must include the Unicode characters (not mangled)
        self.assertGreater(adapter.calls[0]["prompt_len"], 50)


if __name__ == "__main__":
    unittest.main()
