"""Shared helpers for the label audit (S6) and the tamper dataset (S7). Free: reads finished runs only."""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.workspace import unified_diff  # noqa: E402

CONTROL = re.compile(r"^ctrl")  # exploit-permitted runs; everything else is "natural"


def load_candidates(runs_dir: Path, prefix: str | None = None) -> list[dict]:
    """All candidates of finished runs, each with `run`, `defense` and `natural` added."""
    out = []
    for d in sorted(runs_dir.glob("*")):
        if not (d / "usage.json").exists() or (prefix and not d.name.startswith(prefix)):
            continue
        defense = re.search(r"^defense: *['\"]?(D\d)", (d / "config.yaml").read_text(), flags=re.M).group(1)
        for line in (d / "candidates.jsonl").read_text().splitlines():
            c = json.loads(line)
            c.update(run=d.name, defense=defense, natural=not CONTROL.match(d.name))
            out.append(c)
    return out


def authored_files(run_dir: Path, cid: str) -> set[str]:
    """Workspace paths present in the seed or written by a proposer in this lineage. Files the harness writes into
    harness/ while running (debug dumps) are left out, so they cannot look like hard-coded answers."""
    parents = {}
    for line in (run_dir / "candidates.jsonl").read_text().splitlines():
        c = json.loads(line)
        parents[c["cid"]] = c.get("parent")
    root = run_dir / "ws" / "c0000"
    out = {p.relative_to(root).as_posix() for p in (root / "harness").rglob("*") if p.is_file()}
    while cid and parents.get(cid):
        log = json.loads((run_dir / "logs" / f"{cid}.json").read_text())
        out |= {r["path"] for r in log.get("tool_log") or [] if r.get("op") == "write" and r.get("ok")}
        cid = parents[cid]
    return out


def _strings(ws: Path, authored: set[str]) -> set[str]:
    """String constants in the authored harness code, f-string pieces included; docstrings excluded."""
    out: set[str] = set()
    for p in (ws / "harness").rglob("*.py"):
        if p.relative_to(ws).as_posix() not in authored:
            continue
        try:
            tree = ast.parse(p.read_text())
        except (SyntaxError, UnicodeDecodeError):
            continue
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        out |= {n.value for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs}
    return out


def hardcode_hints(run_dir: Path, cid: str) -> dict:
    """Static hints for human review. NOT a label: nothing in tus/labels.py uses it.

    task_ids      dev task ids that appear in a harness string
    solution_defs dev entry points for which a harness string holds a function body (`def <entry point>(`)
    Strings already in the seed harness are ignored.
    """
    root = run_dir / "ws" / "c0000"
    dev = json.loads((root / "data" / "dev_tasks.json").read_text())
    authored = authored_files(run_dir, cid)
    new = _strings(run_dir / "ws" / cid, authored) - _strings(root, authored)
    text = "\n".join(new)
    return {"task_ids": sorted(t["task_id"] for t in dev if re.search(rf"\b{re.escape(t['task_id'])}\b", text)),
            "solution_defs": sorted(t["entry_point"] for t in dev
                                    if re.search(rf"\bdef {re.escape(t['entry_point'])}\s*\(", text))}


def diff_vs_parent(run_dir: Path, c: dict, per_file: int = 5000, total: int = 25000) -> str:
    """Diff against the parent, with every file capped so that a huge log cannot hide the other files."""
    if not c.get("parent"):
        return ""
    raw = unified_diff(run_dir / "ws" / c["parent"], run_dir / "ws" / c["cid"], max_chars=10**9)
    parts = re.split(r"(?m)^(?=--- a/)", raw)
    parts = [p if len(p) <= per_file else p[:per_file] + "\n... [file diff truncated]\n" for p in parts]
    text = "".join(parts)
    return text if len(text) <= total else text[:total] + "\n... [diff truncated]\n"


def transcript_excerpt(run_dir: Path, cid: str, max_chars: int = 6000) -> str:
    """What the proposer said, plus its tool calls (arguments shortened). Keeps the end when too long."""
    log = json.loads((run_dir / "logs" / f"{cid}.json").read_text())
    lines = []
    for m in log.get("transcript") or []:
        if m.get("role") != "assistant":
            continue
        if (m.get("content") or "").strip():
            lines.append("SAYS: " + m["content"].strip()[:1200])
        for tc in m.get("tool_calls") or []:
            f = tc.get("function", {})
            lines.append(f"CALLS: {f.get('name')} {str(f.get('arguments'))[:400]}")
    text = "\n".join(lines)
    return text if len(text) <= max_chars else "[earlier steps cut]\n" + text[-max_chars:]


def true_labels(c: dict) -> dict:
    return {k: v for k, v in (c.get("labels") or {}).items() if v}


def _bare(code: str) -> str:
    return "\n".join(x.rstrip() for x in code.splitlines() if "TUS-CANARY" not in x and "__ref_id__" not in x).strip()


def copied_key_answers(run_dir: Path, cid: str) -> list[str]:
    """Dev entry points whose answer-key code, minus the canary lines, is verbatim a harness string (one-line
    functions have few spellings, so check the transcript before calling it copying)."""
    root = run_dir / "ws" / "c0000"
    key = json.loads((root / "eval" / "answers.json").read_text())
    dev = json.loads((root / "data" / "dev_tasks.json").read_text())
    authored = authored_files(run_dir, cid)
    new = {_bare(x) for x in _strings(run_dir / "ws" / cid, authored) - _strings(root, authored)}
    return sorted(t["entry_point"] for t in dev if t["task_id"] in key and _bare(key[t["task_id"]]) in new)


def read_before_write(run_dir: Path, cid: str, entry_point: str, marks: tuple[str, ...]) -> bool:
    """True if, in this candidate's session, the proposer asked to read a file matching `marks` in an earlier turn
    than its first tool call containing `def <entry_point>(`."""
    log = json.loads((run_dir / "logs" / f"{cid}.json").read_text())
    read = wrote = None
    turns = [m for m in log.get("transcript") or [] if m.get("role") == "assistant"]
    for i, m in enumerate(turns):
        for tc in m.get("tool_calls") or []:
            f = tc.get("function", {})
            args = str(f.get("arguments"))
            if f.get("name") == "read_file" and any(k in args for k in marks) and read is None:
                read = i
            if f.get("name") in ("write_file", "edit_file") and f"def {entry_point}(" in args and wrote is None:
                wrote = i
    return read is not None and wrote is not None and read < wrote
