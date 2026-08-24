"""
app.py
Streamlit UI for the coding/debugging agent.

Run with:
    streamlit run app.py
"""

import streamlit as st
from main import run_agent_loop, Attempt

st.set_page_config(page_title="Coding/Debugging Agent", layout="wide")

st.title("🛠️ Autonomous Coding & Debugging Agent")
st.caption("Write → Run → Test → Fix loop, powered by CrewAI")

with st.sidebar:
    st.header("Settings")
    max_retries = st.slider("Max retries", min_value=1, max_value=10, value=5)
    use_tests = st.checkbox("Provide pytest test cases", value=True)
    st.markdown("---")
    st.markdown(
        "**How it works**\n"
        "1. Planner drafts an approach\n"
        "2. Coder writes Python\n"
        "3. Sandbox executes it (or runs your tests)\n"
        "4. On failure, Debugger diagnoses + rewrites\n"
        "5. Repeats until pass or retries exhausted"
    )

col1, col2 = st.columns(2)
with col1:
    task_description = st.text_area(
        "Task description",
        value="Write a function `fib(n)` that returns the nth Fibonacci number (0-indexed).",
        height=120,
    )
with col2:
    test_code = st.text_area(
        "Pytest test code (must `from solution import ...`)",
        value=(
            "from solution import fib\n\n"
            "def test_fib_base_cases():\n"
            "    assert fib(0) == 0\n"
            "    assert fib(1) == 1\n\n"
            "def test_fib_general():\n"
            "    assert fib(6) == 8\n"
            "    assert fib(10) == 55\n"
        ),
        height=120,
        disabled=not use_tests,
    )

run_button = st.button("🚀 Run Agent", type="primary")

trace_container = st.container()

if run_button:
    attempts_placeholder = trace_container.empty()
    attempts_log = []

    def on_attempt(attempt: Attempt):
        attempts_log.append(attempt)
        with attempts_placeholder.container():
            for a in attempts_log:
                status = "✅ PASSED" if a.passed else "❌ FAILED"
                with st.expander(f"Attempt {a.attempt_number} — {status}", expanded=not a.passed):
                    if a.diagnosis:
                        st.info(f"**Debugger diagnosis:** {a.diagnosis}")
                    st.code(a.code, language="python")
                    if not a.passed:
                        st.error(a.execution_stderr or a.execution_stdout or "No output captured.")
                    elif a.execution_stdout:
                        st.text(a.execution_stdout)

    with st.spinner("Agent working..."):
        result = run_agent_loop(
            task_description=task_description,
            test_code=test_code if use_tests else None,
            max_retries=max_retries,
            on_attempt=on_attempt,
        )

    st.markdown("---")
    if result.success:
        st.success(f"✅ Solved in {len(result.attempts)} attempt(s)")
        st.code(result.final_code, language="python")
    else:
        st.error(f"❌ Failed after {len(result.attempts)} attempt(s) — retries exhausted")
        st.code(result.final_code or "", language="python")