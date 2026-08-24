"""
main.py
The write -> run -> test -> fix loop.

Usage (CLI):
    python main.py

Or import `run_agent_loop` from app.py (Streamlit) for a live trace UI.
"""

from dataclasses import dataclass, field
from typing import Optional, Callable, List
from crewai import Crew, Process

from agents import (
    build_planner_agent,
    build_coder_agent,
    build_debugger_agent,
    make_plan_task,
    make_code_task,
    make_debug_task,
)
from sandbox_executor import SandboxExecutor, strip_markdown_fences


@dataclass
class Attempt:
    attempt_number: int
    code: str
    execution_stdout: str
    execution_stderr: str
    passed: bool
    diagnosis: Optional[str] = None


@dataclass
class LoopResult:
    success: bool
    attempts: List[Attempt] = field(default_factory=list)
    final_code: Optional[str] = None


def run_agent_loop(
    task_description: str,
    test_code: Optional[str] = None,
    max_retries: int = 5,
    on_attempt: Optional[Callable[[Attempt], None]] = None,
) -> LoopResult:
    """
    Runs the plan -> code -> execute -> (debug -> re-execute)* loop.

    task_description: natural-language description of what the code should do.
    test_code: optional pytest file content that does `from solution import ...`.
                If omitted, success = "ran without raising an exception".
    max_retries: hard cap on debug/retry cycles.
    on_attempt: optional callback fired after every attempt (for live UI streaming).
    """
    planner = build_planner_agent()
    coder = build_coder_agent()
    debugger = build_debugger_agent()
    executor = SandboxExecutor(timeout_seconds=10)

    # --- Step 1: Plan -------------------------------------------------
    plan_crew = Crew(
        agents=[planner],
        tasks=[make_plan_task(planner, task_description)],
        process=Process.sequential,
        verbose=False,
    )
    plan_result = str(plan_crew.kickoff())

    # --- Step 2: Initial code generation -------------------------------
    code_crew = Crew(
        agents=[coder],
        tasks=[make_code_task(coder, task_description, plan_result)],
        process=Process.sequential,
        verbose=False,
    )
    code = strip_markdown_fences(str(code_crew.kickoff()))

    result = LoopResult(success=False, attempts=[])

    for attempt_num in range(1, max_retries + 1):
        if test_code:
            exec_result = executor.run_with_tests(code, test_code)
            passed = bool(exec_result.tests_passed)
            error_output = exec_result.test_output or exec_result.stderr
        else:
            exec_result = executor.run_code(code)
            passed = exec_result.success
            error_output = exec_result.stderr

        attempt = Attempt(
            attempt_number=attempt_num,
            code=code,
            execution_stdout=exec_result.stdout,
            execution_stderr=exec_result.stderr,
            passed=passed,
        )
        result.attempts.append(attempt)
        if on_attempt:
            on_attempt(attempt)

        if passed:
            result.success = True
            result.final_code = code
            return result

        if attempt_num == max_retries:
            break  # exhausted retries, exit loop with failure

        # --- Debug step --------------------------------------------------
        debug_crew = Crew(
            agents=[debugger],
            tasks=[make_debug_task(debugger, task_description, code, error_output)],
            process=Process.sequential,
            verbose=False,
        )
        debug_output = str(debug_crew.kickoff())

        # Split "BUG: ..." diagnosis line from the corrected code that follows
        diagnosis = None
        if debug_output.strip().startswith("BUG:"):
            first_line, _, rest = debug_output.partition("\n")
            diagnosis = first_line.replace("BUG:", "").strip()
            code = strip_markdown_fences(rest)
        else:
            code = strip_markdown_fences(debug_output)

        attempt.diagnosis = diagnosis

    result.final_code = code
    return result


if __name__ == "__main__":
    # Simple CLI smoke test
    task = "Write a function `fib(n)` that returns the nth Fibonacci number (0-indexed)."
    test = (
        "from solution import fib\n\n"
        "def test_fib_base_cases():\n"
        "    assert fib(0) == 0\n"
        "    assert fib(1) == 1\n\n"
        "def test_fib_general():\n"
        "    assert fib(6) == 8\n"
        "    assert fib(10) == 55\n"
    )

    def print_attempt(a: Attempt):
        status = "✅ PASSED" if a.passed else "❌ FAILED"
        print(f"\n--- Attempt {a.attempt_number}: {status} ---")
        print(a.code)
        if not a.passed:
            print("Error:", a.execution_stderr or a.execution_stdout)

    outcome = run_agent_loop(task, test_code=test, max_retries=5, on_attempt=print_attempt)
    print("\n=== FINAL RESULT ===")
    print("Success:", outcome.success)
    print("Total attempts:", len(outcome.attempts))