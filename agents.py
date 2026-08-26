"""
agents.py
Defines the CrewAI agents: Planner, Coder, Debugger.
Execution itself is NOT an LLM agent — it's the deterministic SandboxExecutor
(agents shouldn't "pretend" to run code; a real sandbox does that).
"""

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM
import os

from project_utils import FILE_MARKER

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
            "only on what's needed to satisfy the task and its test cases. "
            "For multi-file tasks you also decide the file layout up front — "
            "which files exist and what each is responsible for."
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
            "can import them via `from solution import ...`. When asked for "
            "a multi-file project, you split responsibilities across files "
            "sensibly instead of cramming everything into one file."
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
            "re-run directly. For multi-file projects you output the FULL "
            "content of every file in the project, even ones you didn't "
            "change, so the whole project can be rewritten from your answer."
        ),
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
    )


# ---------------------------------------------------------------------------
# Single-file tasks (unchanged — existing single-function flow keeps working)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Multi-file project tasks (new — stretch goal)
# ---------------------------------------------------------------------------
# Format contract shared by planner/coder/debugger for multi-file work:
#   ### FILE: <relative_path>
#   <full content of that file>
#   ### FILE: <relative_path>
#   <full content>
# Parsed by project_utils.parse_project_files().

_PROJECT_FORMAT_INSTRUCTIONS = (
    f"Output the project as one or more files using EXACTLY this format, "
    f"with no other text before, between, or after the blocks:\n\n"
    f"{FILE_MARKER} <relative/path/to/file.py>\n"
    f"<full file content>\n\n"
    f"{FILE_MARKER} <relative/path/to/another_file.py>\n"
    f"<full file content>\n\n"
    "Keep the project flat (no subfolders/packages) unless the task "
    "explicitly requires them. Name the file that should be run directly "
    "'main.py' unless told otherwise. If test files are part of the task, "
    "name them test_*.py so pytest can discover them."
)


def make_project_plan_task(agent: Agent, task_description: str) -> Task:
    return Task(
        description=(
            f"Task for the coder: {task_description}\n\n"
            "This is a MULTI-FILE project. Produce a short implementation "
            "plan (3-6 bullets) that includes: the list of files you intend "
            "to create, what each file is responsible for, and which file "
            "(if any) is the entrypoint. Do not write code yet."
        ),
        expected_output="A short bullet-point plan naming each file and its responsibility.",
        agent=agent,
    )


def make_project_code_task(agent: Agent, task_description: str, plan: str) -> Task:
    return Task(
        description=(
            f"Task: {task_description}\n\n"
            f"Plan to follow:\n{plan}\n\n"
            f"Write the full multi-file solution now.\n\n{_PROJECT_FORMAT_INSTRUCTIONS}"
        ),
        expected_output="One or more '### FILE:' blocks containing the full project.",
        agent=agent,
    )


def make_project_debug_task(
    agent: Agent, task_description: str, project_text: str, error: str
) -> Task:
    return Task(
        description=(
            f"Original task: {task_description}\n\n"
            f"Current project files:\n{project_text}\n\n"
            f"Error / failing test output:\n{error}\n\n"
            "Diagnose the bug in ONE sentence (prefixed with 'BUG: '), then "
            f"output the FULL corrected project.\n\n{_PROJECT_FORMAT_INSTRUCTIONS}\n\n"
            "Include EVERY file from the project above, even files you did "
            "not need to change — the whole project is rewritten from your "
            "answer, so omitting a file deletes it."
        ),
        expected_output="One-sentence diagnosis, then the full corrected project as '### FILE:' blocks.",
        agent=agent,
    )