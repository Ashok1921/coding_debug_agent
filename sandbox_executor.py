"""
sandbox_executor.py
Runs generated Python code (and optional pytest test cases) in an isolated
subprocess, with a timeout, and returns structured results.

MVP scope: local subprocess sandbox (not Docker). Good enough for a portfolio
demo; swap for Docker/e2b later if you want to show "safe execution" as a
talking point in interviews.
"""

import subprocess
import sys
import tempfile
import os
import textwrap
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExecutionResult:
    success: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0
    timed_out: bool = False
    test_output: Optional[str] = None
    tests_passed: Optional[bool] = None


class SandboxExecutor:
    def __init__(self, timeout_seconds: int = 10):
        self.timeout_seconds = timeout_seconds

    def run_code(self, code: str) -> ExecutionResult:
        """Run raw Python code (no tests) and capture stdout/stderr."""
        with tempfile.TemporaryDirectory() as tmpdir:
            code_path = os.path.join(tmpdir, "solution.py")
            with open(code_path, "w", encoding="utf-8") as f:
                f.write(code)

            try:
                proc = subprocess.run(
                    [sys.executable, code_path],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                    cwd=tmpdir,
                )
                return ExecutionResult(
                    success=(proc.returncode == 0),
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    returncode=proc.returncode,
                )
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    stderr=f"Execution timed out after {self.timeout_seconds}s "
                            f"(possible infinite loop).",
                    timed_out=True,
                )

    def run_with_tests(self, code: str, test_code: str) -> ExecutionResult:
        """
        Write solution.py + test_solution.py into a temp dir and run pytest.
        test_code should `from solution import ...` to import the agent's code.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            solution_path = os.path.join(tmpdir, "solution.py")
            test_path = os.path.join(tmpdir, "test_solution.py")

            with open(solution_path, "w", encoding="utf-8") as f:
                f.write(code)
            with open(test_path, "w", encoding="utf-8") as f:
                f.write(test_code)

            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", test_path, "-v", "--tb=short"],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                    cwd=tmpdir,
                )
                passed = proc.returncode == 0
                return ExecutionResult(
                    success=passed,
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    returncode=proc.returncode,
                    test_output=proc.stdout + "\n" + proc.stderr,
                    tests_passed=passed,
                )
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    stderr=f"Test run timed out after {self.timeout_seconds}s.",
                    timed_out=True,
                    tests_passed=False,
                )


def strip_markdown_fences(text: str) -> str:
    """LLMs love wrapping code in ```python fences — strip them before executing."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]  # drop opening fence (with or without language tag)
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
    return textwrap.dedent(text).strip()