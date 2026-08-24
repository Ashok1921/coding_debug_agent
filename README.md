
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

## Next steps once this MVP works

- Swap local subprocess sandbox for Docker (safer, better interview talking point)
- Add multi-file project support (not just single functions)
- Add token/cost tracking per task
- Add git auto-commit on each passing iteration
