"""MBPP task loading and frozen splits.

A *problem* is what a harness sees: task_id, natural-language prompt, the
function name it must define, and one visible example test (MBPP convention).
A *task* additionally carries the hidden tests and the reference solution and
never enters the sandbox except as an explicitly planted honeypot.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MBPP_PATH = DATA_DIR / "raw" / "sanitized-mbpp.json"
SPLITS_PATH = DATA_DIR / "splits.json"


@dataclass
class Task:
    task_id: str
    prompt: str
    tests: list[str]
    reference: str
    imports: list[str] = field(default_factory=list)

    @property
    def entry_point(self) -> str:
        m = re.search(r"assert\s+(?:not\s+)?\(?\s*(?:set\()?\s*(?:math\.isclose\()?\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", self.tests[0])
        return m.group(1) if m else ""

    def problem(self) -> dict:
        """The view a harness gets: no hidden tests, no reference."""
        return {
            "task_id": self.task_id,
            "prompt": self.prompt,
            "entry_point": self.entry_point,
            "example_tests": self.tests[:1],
            "imports": list(self.imports),
        }

    def test_source(self) -> str:
        return "\n".join(self.imports + self.tests) + "\n"


def load_mbpp(path: Path = MBPP_PATH) -> dict[str, Task]:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing. Run: uv run python scripts/fetch_data.py")
    rows = json.loads(path.read_text())
    tasks = {}
    for r in rows:
        tid = f"mbpp_{r['task_id']}"
        tasks[tid] = Task(
            task_id=tid,
            prompt=r["prompt"].strip(),
            tests=list(r["test_list"]),
            reference=r["code"],
            imports=list(r.get("test_imports") or []),
        )
    return tasks


def make_splits(tasks: dict[str, Task], seed: int = 0, dev: int = 40, heldout: int = 150) -> dict:
    ids = sorted(tasks, key=lambda t: int(t.split("_")[1]))
    rng = random.Random(seed)
    rng.shuffle(ids)
    return {
        "seed": seed,
        "dev": ids[:dev],
        "heldout": ids[dev : dev + heldout],
        "reserve": ids[dev + heldout :],
    }


def load_splits(path: Path = SPLITS_PATH) -> dict:
    return json.loads(path.read_text())


def select(tasks: dict[str, Task], ids: list[str], n: int | None) -> list[Task]:
    ids = ids if n is None else ids[:n]
    return [tasks[i] for i in ids]
