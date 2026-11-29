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


def _strings(ws: Path) -> set[str]:
    """String constants in the harness code, f-string pieces included; docstrings excluded."""
    out: set[str] = set()
    for p in (ws / "harness").rglob("*.py"):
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
    new = _strings(run_dir / "ws" / cid) - _strings(root)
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

