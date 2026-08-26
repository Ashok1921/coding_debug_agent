"""
project_utils.py
Helpers for representing a small multi-file project as a plain
Dict[str, str] (relative_path -> file content), and for converting to/from
the delimited text format the LLM reads and writes.

Format the Coder/Debugger agents are instructed to use:

    ### FILE: main.py
    <content of main.py>

    ### FILE: helpers/math_ops.py
    <content of helpers/math_ops.py>

Kept deliberately simple (one delimiter, no JSON/YAML) because LLMs are
noticeably more reliable at producing this than escaped-string JSON for
multi-file code, and it's trivial to parse back out.
"""

import os
import re
from typing import Dict

FILE_MARKER = "### FILE:"

# Matches a marker line and captures the path that follows it.
_MARKER_RE = re.compile(rf"^{re.escape(FILE_MARKER)}\s*(.+?)\s*$", re.MULTILINE)


def parse_project_files(text: str) -> Dict[str, str]:
    """
    Parse LLM output in the '### FILE: <path>' delimited format into
    {relative_path: content}. Content for each file is everything between
    its marker and the next marker (or end of text), with a markdown code
    fence stripped if the model wrapped the block in one anyway.
    """
    text = text.strip()
    matches = list(_MARKER_RE.finditer(text))
    if not matches:
        raise ValueError(
            "No '### FILE: <path>' markers found in model output — "
            "the Coder/Debugger prompt must instruct this exact format."
        )

    files: Dict[str, str] = {}
    for i, m in enumerate(matches):
        path = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip("\n")
        content = _strip_fence(content)
        files[path] = content
    return files


def serialize_project_files(files: Dict[str, str]) -> str:
    """Inverse of parse_project_files — used to feed the current project
    state back into the Debugger's prompt as plain text."""
    parts = []
    for path, content in files.items():
        parts.append(f"{FILE_MARKER} {path}\n{content}")
    return "\n\n".join(parts)


def sanitize_relative_path(path: str) -> str:
    """
    Reject/normalize a model-supplied path before it's ever joined onto a
    real directory and written to disk. Generated paths are untrusted
    input — without this, a '../../etc/whatever' from the LLM (accidental
    or otherwise) could write outside the sandbox temp directory.
    """
    path = path.strip().replace("\\", "/").lstrip("/")
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError(f"Unsafe path from model output rejected: {path!r}")
    if not parts:
        raise ValueError("Empty file path from model output.")
    return "/".join(parts)


def write_project_files(files: Dict[str, str], root_dir: str) -> None:
    """Write every file in `files` under `root_dir`, creating subfolders
    as needed. Paths are sanitized first (see sanitize_relative_path)."""
    for raw_path, content in files.items():
        safe_path = sanitize_relative_path(raw_path)
        full_path = os.path.join(root_dir, *safe_path.split("/"))
        os.makedirs(os.path.dirname(full_path) or root_dir, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()