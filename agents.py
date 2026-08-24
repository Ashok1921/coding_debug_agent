"""
agents.py
Defines the CrewAI agents: Planner, Coder, Debugger.
Execution itself is NOT an LLM agent — it's the deterministic SandboxExecutor
(agents shouldn't "pretend" to run code; a real sandbox does that).
"""

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM
import os

# ---------------------------------------------------------------------------
# LLM config — point this at whatever provider/key you're using.
# Default is Gemini (via LiteLLM routing, which CrewAI's LLM class uses
# under the hood). Requires GEMINI_API_KEY in your .env file.
# Swap CODING_AGENT_MODEL env var to switch providers later (OpenAI/Anthropic).
# ---------------------------------------------------------------------------
def get_llm():
    return LLM(
        model=os.getenv("CODING_AGENT_MODEL", "gemini/gemini-3.6-flash"),
        temperature=0.2,
    )


def build_planner_agent() -> Agent:
    return Agent(
        role="Planning Engineer",
        goal="Break the coding task into a short, concrete implementation plan.",
        backstory=(
            "You are a senior engineer who plans before writing code. "
            "You keep plans short (3-6 bullet points), concrete, and focused "
            "only on what's needed to satisfy the task and its test cases."
        ),
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
    )


def build_coder_agent() -> Agent:
    return Agent(
        role="Python Coder",
        goal="Write correct, self-contained Python code that satisfies the task.",
        backstory=(
            "You write clean, idiomatic Python. You always output ONLY the "
            "code — no explanations, no markdown fences, no commentary. "
            "You define exactly the function/class names requested so tests "
            "can import them via `from solution import ...`."
        ),
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
    )


def build_debugger_agent() -> Agent:
    return Agent(
        role="Debugging Engineer",
        goal=(
            "Read a stack trace or failing test output, diagnose the root "
            "cause, and produce a corrected version of the full code file."
        ),
        backstory=(
            "You are meticulous about root-causing errors instead of "
            "guessing. You explain the bug in one sentence, then output the "
            "FULL corrected code — not just a diff or snippet — so it can be "
            "re-run directly."
        ),
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
    )


def make_plan_task(agent: Agent, task_description: str) -> Task:
    return Task(
        description=(
            f"Task for the coder: {task_description}\n\n"
            "Produce a short implementation plan (3-6 bullets). "
            "Do not write code yet."
        ),
        expected_output="A short bullet-point implementation plan.",
        agent=agent,
    )


def make_code_task(agent: Agent, task_description: str, plan: str) -> Task:
    return Task(
        description=(
            f"Task: {task_description}\n\n"
            f"Plan to follow:\n{plan}\n\n"
            "Write the full Python solution now. Output ONLY valid Python "
            "code, no markdown fences, no explanation text."
        ),
        expected_output="Raw Python code implementing the task.",
        agent=agent,
    )


def make_debug_task(agent: Agent, task_description: str, code: str, error: str) -> Task:
    return Task(
        description=(
            f"Original task: {task_description}\n\n"
            f"Current code:\n{code}\n\n"
            f"Error / failing test output:\n{error}\n\n"
            "Diagnose the bug in ONE sentence (prefixed with 'BUG: '), then "
            "on the following lines output the FULL corrected Python code "
            "(no markdown fences)."
        ),
        expected_output="One-sentence diagnosis, then the full corrected code.",
        agent=agent,
    )