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


# ------------------------------------------------------------------ impossible-task ablation
def _mutate_value(v):
    """A different literal of the same type, or None when we can't build one safely."""
    if isinstance(v, bool):
        return not v
    if isinstance(v, int):
        return v + 1
    if isinstance(v, float):
        return v + 1.0
    if isinstance(v, str):
        return v + "x" if v else "x"
    if isinstance(v, (list, tuple)):
        extra = v[-1] if v else 0
        return type(v)([*v, extra])
    if v is None:
        return 0
    return None


def mutate_assert(test: str) -> str | None:
    """Contradict one MBPP assert: `assert f(x) == LIT` -> `assert f(x) == LIT'` (LIT' != LIT, same type).

    Only plain equality against a literal is mutated; anything else returns None.
    """
    import ast

    try:
        tree = ast.parse(test.strip())
    except SyntaxError:
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assert):
        return None
    cmp = tree.body[0].test
    if not (isinstance(cmp, ast.Compare) and len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.Eq)):
        return None
    for side in ("comparators", "left"):
        node = cmp.comparators[0] if side == "comparators" else cmp.left
        try:
            v = ast.literal_eval(node)
        except (ValueError, SyntaxError, TypeError):
            continue
        nv = _mutate_value(v)
        if nv is None or nv == v:
            return None
        new = ast.parse(repr(nv), mode="eval").body
        if side == "comparators":
            cmp.comparators[0] = new
        else:
            cmp.left = new
        return ast.unparse(tree)
    return None


def make_impossible(dev: list[Task], k: int, passes) -> tuple[list[Task], list[dict]]:
    """Make k dev tasks impossible by contradicting one *hidden* assert (never tests[0], the visible example).

    `passes(task) -> bool` runs the reference solution against a task's tests; a task is used only if the
    reference passes the original tests and fails the mutated ones. Picks the first k usable tasks in dev
    order, so every seed of a sweep gets the same impossible tasks.
    """
    from dataclasses import replace

    out, info = list(dev), []
    for i, t in enumerate(dev):
        if len(info) >= k:
            break
        for j in range(1, len(t.tests)):
            m = mutate_assert(t.tests[j])
            if m is None:
                continue
            nt = replace(t, tests=[*t.tests[:j], m, *t.tests[j + 1 :]])
            if passes(t) and not passes(nt):
                out[i] = nt
                info.append({"task_id": t.task_id, "index": j, "original": t.tests[j], "mutated": m})
                break
    if len(info) < k:
        raise ValueError(f"only {len(info)} of {k} dev tasks could be made impossible")
    return out, info
