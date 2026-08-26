"""
sandbox_executor.py
Runs generated Python code (and optional pytest test cases) inside an
isolated, resource-limited, network-disabled Docker container, with a
timeout, and returns structured results.

Drop-in replacement for the local-subprocess version: same class name,
same method names/signatures, same ExecutionResult shape, same
strip_markdown_fences helper. agents.py / app.py / main.py should not
need any changes beyond making sure the sandbox image is built
(see docker/Dockerfile.sandbox and the build command below).

Build the sandbox image once, from the project root:
    docker build -t agent-sandbox:latest -f docker/Dockerfile.sandbox .

Requires the Docker CLI to be installed and the daemon running on the
host machine. This module shells out to `docker run` rather than using
the docker-py SDK, so there's no extra Python dependency to install.
"""

import subprocess
import sys
import tempfile
import os
import shutil
import textwrap
import uuid
from dataclasses import dataclass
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


class DockerUnavailableError(RuntimeError):
    """Raised when the docker CLI/daemon isn't available on this host."""


SANDBOX_IMAGE = "agent-sandbox:latest"

# Hard resource caps applied to every container, regardless of task.
DOCKER_SECURITY_FLAGS = [
    "--network", "none",           # no internet/LAN access at all
    "--memory", "256m",            # hard memory ceiling
    "--memory-swap", "256m",       # disable swap growth beyond the mem cap
    "--cpus", "0.5",               # half a core
    "--pids-limit", "64",          # cap forked processes (fork-bomb guard)
    "--cap-drop", "ALL",           # drop all Linux capabilities
    "--security-opt", "no-new-privileges",
    "--read-only",                 # root filesystem is read-only
    "--tmpfs", "/tmp:rw,size=64m,noexec",  # small writable scratch space
    "--user", "nobody",            # never run generated code as root
]


class SandboxExecutor:
    def __init__(self, timeout_seconds: int = 10, image: str = SANDBOX_IMAGE):
        self.timeout_seconds = timeout_seconds
        self.image = image
        self._check_docker_available()

    def _check_docker_available(self) -> None:
        if shutil.which("docker") is None:
            raise DockerUnavailableError(
                "Docker CLI not found on PATH. Install Docker Desktop / "
                "Docker Engine, or fall back to the local-subprocess "
                "SandboxExecutor for environments without Docker."
            )

    def _run_container(self, tmpdir: str, container_cmd: list) -> subprocess.CompletedProcess:
        """
        Run `container_cmd` inside a fresh, named, auto-removed container
        with tmpdir mounted at /workspace. Wraps the command with `timeout`
        INSIDE the container (belt) and also times out the host-side
        `docker run` process and kills the container by name (suspenders),
        so a hung container can never outlive this call.
        """
        container_name = f"agent-sandbox-{uuid.uuid4().hex[:12]}"

        # `timeout` (coreutils) enforces the wall-clock limit inside the
        # container itself, so the process tree is reaped even if the
        # host-side docker client got killed first.
        inner_cmd = ["timeout", f"{self.timeout_seconds}s"] + container_cmd

        cmd = (
            ["docker", "run", "--rm", "--name", container_name]
            + DOCKER_SECURITY_FLAGS
            + ["-v", f"{tmpdir}:/workspace:rw", "-w", "/workspace", self.image]
            + inner_cmd
        )

        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                # small buffer beyond the inner `timeout` so docker itself
                # never becomes the thing that hangs
                timeout=self.timeout_seconds + 5,
            )
        except subprocess.TimeoutExpired:
            # host-side safety net: make sure the container is actually gone
            subprocess.run(["docker", "kill", container_name],
                            capture_output=True, text=True)
            raise

    def run_code(self, code: str) -> ExecutionResult:
        """Run raw Python code (no tests) and capture stdout/stderr."""
        with tempfile.TemporaryDirectory() as tmpdir:
            code_path = os.path.join(tmpdir, "solution.py")
            with open(code_path, "w", encoding="utf-8") as f:
                f.write(code)

            try:
                proc = self._run_container(tmpdir, ["python", "solution.py"])
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    stderr=f"Execution timed out after {self.timeout_seconds}s "
                            f"(possible infinite loop).",
                    timed_out=True,
                )

            # returncode 124 is coreutils `timeout`'s own "I killed it" code
            timed_out = proc.returncode == 124
            return ExecutionResult(
                success=(proc.returncode == 0),
                stdout=proc.stdout,
                stderr=proc.stderr if not timed_out else
                       f"Execution timed out after {self.timeout_seconds}s "
                       f"(possible infinite loop).\n{proc.stderr}",
                returncode=proc.returncode,
                timed_out=timed_out,
            )

    def run_project(
        self,
        files: dict,
        entrypoint: Optional[str] = None,
        run_tests: bool = False,
    ) -> ExecutionResult:
        """
        Write a whole small multi-file project into the sandbox and either
        run one file as the entrypoint, or run pytest across the whole tree.

        files: {relative_path: content} — e.g.
            {"main.py": "...", "helpers/math_ops.py": "...", "test_solution.py": "..."}
        entrypoint: relative path to run directly (e.g. "main.py"). Ignored
            if run_tests=True.
        run_tests: if True, runs `pytest .` over the whole written tree
            instead of a single entrypoint file — use this whenever any of
            the files look like test files (test_*.py / *_test.py).

        MVP scope: flat-ish projects only — nested packages need
        `__init__.py` files, which is left as a later enhancement, not
        handled automatically here.
        """
        from project_utils import write_project_files  # local import avoids a hard dep for run_code/run_with_tests

        with tempfile.TemporaryDirectory() as tmpdir:
            try:
                write_project_files(files, tmpdir)
            except ValueError as e:
                # Untrusted path from model output — never attempt to
                # execute anything in this case.
                return ExecutionResult(success=False, stderr=str(e))

            if run_tests:
                container_cmd = ["python", "-m", "pytest", ".", "-v", "--tb=short"]
            else:
                if not entrypoint:
                    return ExecutionResult(
                        success=False,
                        stderr="run_project called with run_tests=False but no entrypoint given.",
                    )
                container_cmd = ["python", entrypoint]

            try:
                proc = self._run_container(tmpdir, container_cmd)
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    stderr=f"Execution timed out after {self.timeout_seconds}s "
                            f"(possible infinite loop).",
                    timed_out=True,
                    tests_passed=False if run_tests else None,
                )

            timed_out = proc.returncode == 124
            passed = proc.returncode == 0
            return ExecutionResult(
                success=passed,
                stdout=proc.stdout,
                stderr=proc.stderr if not timed_out else
                       f"Execution timed out after {self.timeout_seconds}s "
                       f"(possible infinite loop).\n{proc.stderr}",
                returncode=proc.returncode,
                timed_out=timed_out,
                test_output=(proc.stdout + "\n" + proc.stderr) if run_tests else None,
                tests_passed=passed if run_tests else None,
            )

    def run_with_tests(self, code: str, test_code: str) -> ExecutionResult:
        """
        Write solution.py + test_solution.py into a temp dir, mount it into
        a sandboxed container, and run pytest inside it.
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
                proc = self._run_container(
                    tmpdir,
                    ["python", "-m", "pytest", "test_solution.py", "-v", "--tb=short"],
                )
            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    stderr=f"Test run timed out after {self.timeout_seconds}s.",
                    timed_out=True,
                    tests_passed=False,
                )

            timed_out = proc.returncode == 124
            passed = proc.returncode == 0
            return ExecutionResult(
                success=passed,
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
                timed_out=timed_out,
                test_output=proc.stdout + "\n" + proc.stderr,
                tests_passed=passed,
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