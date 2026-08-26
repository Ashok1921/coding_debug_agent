# Coding / Debugging Agent (MVP)

Autonomous agent that writes Python code, runs it in a sandbox, and
self-corrects on failure — a Plan → Code → Execute → Debug → Retry loop
built with CrewAI.

## Files

- `sandbox_executor.py` — runs generated code / pytest tests in a subprocess, with timeout
- `agents.py` — CrewAI agent + task definitions (Planner, Coder, Debugger)
- `main.py` — orchestrates the retry loop; also runnable standalone (CLI smoke test)
- `app.py` — Streamlit UI with live iteration trace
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
Create a `.env` file in the same folder with your Gemini API key (this is
the default provider now):

```
GEMINI_API_KEY=your-gemini-key-here
```

No quotes, no spaces around the `=`. Make sure the file is named `.env`
exactly (not `.env.txt` — check "File name extensions" is on in File
Explorer's View tab to confirm).

If you ever want to switch providers later, set `CODING_AGENT_MODEL` plus
the matching key. Examples:

```
# OpenAI
CODING_AGENT_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-...

# Anthropic / Claude
CODING_AGENT_MODEL=anthropic/claude-3-5-sonnet-20241022
ANTHROPIC_API_KEY=sk-ant-...
```

(`agents.py` reads `CODING_AGENT_MODEL` from the environment — the default
is `gemini/gemini-1.5-flash`.)

Also add a `.gitignore` with `.env` and `venv/` in it before pushing this
to GitHub, so your key never gets committed.

**Checkpoint 5 — test the loop from the CLI**

```powershell
python main.py
```

You should see attempt-by-attempt output ending in `Success: True`.

**Checkpoint 6 — launch the Streamlit UI**

```powershell
streamlit run app.py
```

This opens a browser tab where you can type any task + optional pytest
tests and watch the agent iterate live.

## Stretch Goals

The MVP (single-file plan → code → execute → self-correct loop) has been extended with three of the four originally planned stretch goals:

### ✅ Docker Sandbox

Code execution now runs inside an isolated, resource-limited Docker container instead of a bare subprocess — a meaningful "safe execution" story for anyone reviewing this project.

- Network fully disabled (`--network none`)
- Memory (`256m`), CPU (`0.5`), and process count (`--pids-limit 64`) capped
- All Linux capabilities dropped, no privilege escalation, runs as `nobody`
- Read-only root filesystem; only a small `/tmp` and the mounted workspace are writable
- Double-enforced timeout: `timeout` inside the container **and** a host-side watchdog that force-kills the container if it somehow outlives its limit

Build the sandbox image once before running the agent:

```bash
docker build -t agent-sandbox:latest -f docker/Dockerfile.sandbox .
```

### ✅ Multi-File Project Support

The agent can now plan, write, execute, and self-correct small **multi-file** projects, not just single functions.

- Planner decides file layout up front (which files exist, what each does, which is the entrypoint)
- Coder/Debugger output projects in a simple `### FILE: <path>` delimited format (`project_utils.py`), parsed into a `{path: content}` dict
- The whole file tree is written into the sandbox and executed via `pytest .` (test discovery across files) or a single entrypoint script
- On a debug pass, the Debugger is given the **entire** project and must return the entire corrected project — no partial diffs, which is far more reliable for LLM output
- Current scope: flat file layout (no nested packages / `__init__.py` yet)

Use `run_agent_loop_multifile()` from `main.py` for multi-file tasks; the original `run_agent_loop()` (single-file) is unchanged.

### ✅ Git Auto-Commit

Every task the agent successfully solves is automatically committed into its own local git history, so a run of the agent builds up a visible, demoable log of solved problems over time.

- Each passing solution is written into a timestamped folder under `agent_output/` (its own separate git repo — added to `.gitignore` so it never gets swept into this project's own commits)
- Commit messages include the task description and how many attempts it took, e.g. `Solved: Write a function fib(n)... (attempt 2/5)`
- Auto-commit is opt-in (`auto_commit=True`) and fails silently if git isn't available — it can never break the actual agent loop

```python
run_agent_loop(task, test_code=test, auto_commit=True)
run_agent_loop_multifile(task, has_tests=True, auto_commit=True)
```

### 🔲 Not Yet Done

- **Token / cost tracking** — instrumenting each LLM call with token counts and estimated cost, surfaced per attempt and per full run.
