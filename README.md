# Coding / Debugging Agent (MVP)

An autonomous plan → code → execute → self-correct loop built with CrewAI. Given a task description (and optional pytest tests), a Planner agent designs an approach, a Coder agent writes the solution, a deterministic sandbox executes it, and a Debugger agent fixes it automatically on failure — up to a configurable retry limit.

## Files

- `sandbox_executor.py` — runs generated code / pytest tests inside an isolated Docker container, with a timeout
- `agents.py` — CrewAI agent + task definitions (Planner, Coder, Debugger), single-file and multi-file variants
- `main.py` — orchestrates the retry loop (`run_agent_loop`, `run_agent_loop_multifile`); also runnable standalone as a CLI smoke test
- `app.py` — Streamlit UI with a live iteration trace
- `project_utils.py` — parses/serializes multi-file projects to and from the `### FILE: <path>` format
- `git_autocommit.py` — commits each passing solution into its own local git history under `agent_output/`
- `token_tracker.py` — tracks token usage and estimated cost across every Planner/Coder/Debugger call
- `docker/Dockerfile.sandbox` — the locked-down image used for code execution
- `requirements.txt` — dependencies

## Setup (Windows / PowerShell)

**Checkpoint 1 — folder placement**

Copy this whole `coding_debug_agent` folder wherever you keep your projects, e.g.:

```
C:\Users\<you>\Projects\coding_debug_agent
```

Open that folder in VS Code.

**Checkpoint 2 — virtual environment**

In VS Code's terminal (PowerShell):

```powershell
cd C:\Users\<you>\Projects\coding_debug_agent
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, run once as admin:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

**Checkpoint 3 — install dependencies**

```powershell
pip install -r requirements.txt
```

**Checkpoint 4 — set your LLM API key**

Create a `.env` file in the same folder with your Gemini API key (the default provider):

```
GEMINI_API_KEY=your-gemini-key-here
```

No quotes, no spaces around the `=`. Make sure the file is named `.env` exactly (not `.env.txt` — check "File name extensions" is on in File Explorer's View tab to confirm).

If you ever want to switch providers later, set `CODING_AGENT_MODEL` plus the matching key. Examples:

```
# OpenAI
CODING_AGENT_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-...

# Anthropic / Claude
CODING_AGENT_MODEL=anthropic/claude-3-5-sonnet-20241022
ANTHROPIC_API_KEY=sk-ant-...
```

(`agents.py` reads `CODING_AGENT_MODEL` from the environment.)

Also make sure `.gitignore` includes `.env`, `venv/`, and `agent_output/` before pushing this to GitHub, so your key never gets committed and the auto-commit output repo doesn't get swept into this project's own history.

**Checkpoint 5 — build the sandbox image**

```powershell
docker build -t agent-sandbox:latest -f docker/Dockerfile.sandbox .
```

**Checkpoint 6 — test the loop from the CLI**

```powershell
python main.py
```

You should see attempt-by-attempt output ending in `Success: True`, plus a token usage summary.

**Checkpoint 7 — launch the Streamlit UI**

```powershell
streamlit run app.py
```

This opens a browser tab where you can type any task + optional pytest tests and watch the agent iterate live.

## Stretch Goals

The MVP has been extended with all four originally planned stretch goals:

### ✅ Docker Sandbox

Code execution runs inside an isolated, resource-limited Docker container instead of a bare subprocess — a real "safe execution" story rather than a toy demo.

- Network fully disabled (`--network none`)
- Memory (`256m`), CPU (`0.5`), and process count (`--pids-limit 64`) capped
- All Linux capabilities dropped, no privilege escalation, runs as `nobody`
- Read-only root filesystem; only a small `/tmp` and the mounted workspace are writable
- Double-enforced timeout: `timeout` inside the container **and** a host-side watchdog that force-kills the container if it somehow outlives its limit

### ✅ Multi-File Project Support

The agent can plan, write, execute, and self-correct small **multi-file** projects, not just single functions.

- Planner decides file layout up front (which files exist, what each does, which is the entrypoint)
- Coder/Debugger output projects in a simple `### FILE: <path>` delimited format (`project_utils.py`), parsed into a `{path: content}` dict
- The whole file tree is written into the sandbox and executed via `pytest .` (test discovery across files) or a single entrypoint script
- On a debug pass, the Debugger is given the **entire** project and must return the entire corrected project — no partial diffs, which is far more reliable for LLM output
- Current scope: flat file layout (no nested packages / `__init__.py` yet)

Use `run_agent_loop_multifile()` for multi-file tasks; the original `run_agent_loop()` (single-file) is unchanged.

### ✅ Git Auto-Commit

Every task the agent successfully solves is automatically committed into its own local git history, so a run of the agent builds up a visible, demoable log of solved problems over time.

- Each passing solution is written into a timestamped folder under `agent_output/` (its own separate git repo)
- Commit messages include the task description and how many attempts it took, e.g. `Solved: Write a function fib(n)... (attempt 2/5)`
- Auto-commit is opt-in (`auto_commit=True`) and fails silently if git isn't available — it can never break the actual agent loop

```python
run_agent_loop(task, test_code=test, auto_commit=True)
run_agent_loop_multifile(task, has_tests=True, auto_commit=True)
```

### ✅ Token / Cost Tracking

Every Planner/Coder/Debugger call is instrumented with token usage and a rough cost estimate, surfaced as a summary at the end of each run.

- Reads CrewAI's `crew.usage_metrics` after each `kickoff()` call (`token_tracker.py`) — defensive against version differences, never crashes the agent loop if usage data is missing
- Accumulates prompt/completion/total tokens and request count across the whole plan → code → debug loop, including every retry
- Estimates USD cost via a small per-model pricing table (currently ballpark figures — update `PRICING_PER_1K_TOKENS` in `token_tracker.py` with your model's real rate for accurate numbers)
- Example output: `Tokens: 2,005 total (556 prompt / 1,449 completion) across 2 requests | Est. cost: $0.00000`

`LoopResult.token_summary` holds the human-readable line; access `.prompt_tokens` / `.completion_tokens` / `.estimated_cost_usd` directly on a `TokenTracker` instance for programmatic use.

---

All four stretch goals are complete, tested end-to-end (single-file and multi-file), and backed up on the `multi-file-support` branch.
