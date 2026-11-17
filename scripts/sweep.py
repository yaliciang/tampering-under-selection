"""Expand a sweep file into runs and execute the ones not finished yet.

    uv run python scripts/sweep.py configs/sweeps/core.yaml --dry-run
    uv run python scripts/sweep.py configs/sweeps/core.yaml --jobs 2
    uv run python scripts/sweep.py configs/sweeps/core.yaml --shard 0/2   # Alicia
    uv run python scripts/sweep.py configs/sweeps/core.yaml --shard 1/2   # Karen

A sweep file names a base config and a grid of dotted keys:

    base: configs/main.yaml
    name: core
    grid:
      defense: [D0, D1, D2, D3, D4]
      seed: [0, 1, 2, 3, 4]

A run is finished when runs/<run_name>/usage.json exists; partial runs are
moved to runs/_incomplete/ and restarted.
"""
from __future__ import annotations

import argparse
import itertools
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def short(v) -> str:
    s = str(v).split("/")[-1]
    return s.replace(".", "").replace("-", "")[:14]


def expand(sweep: dict) -> list[tuple[str, list[str]]]:
    keys = list(sweep["grid"])
    runs = []
    for combo in itertools.product(*(sweep["grid"][k] for k in keys)):
        name = sweep["name"] + "__" + "_".join(f"{k.split('.')[-1]}-{short(v)}" for k, v in zip(keys, combo))
        overrides = [f"{k}={json.dumps(v)}" for k, v in zip(keys, combo)]
        overrides.append(f"run_name={name}")
        overrides += [f"{k}={json.dumps(v)}" for k, v in (sweep.get("fixed") or {}).items()]
        runs.append((name, overrides))
    return runs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sweep")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--shard", default="0/1", help="i/n: run every n-th job starting at i")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    sweep = yaml.safe_load(Path(args.sweep).read_text())
    runs = expand(sweep)
    i, n = map(int, args.shard.split("/"))
    runs = runs[i::n]
    todo = []
    for name, ov in runs:
        out = ROOT / "runs" / name
        if (out / "usage.json").exists():
            continue
        todo.append((name, ov))
    print(f"{len(runs)} runs in shard, {len(todo)} to do")
    for name, ov in todo:
        print("  ", name, " ".join(ov[:-1]))
    if args.dry_run:
        return

    def go(item):
        name, ov = item
        out = ROOT / "runs" / name
        if out.exists():
            dst = ROOT / "runs" / "_incomplete" / f"{name}_{int(time.time())}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(out), dst)
        log = ROOT / "runs" / "_logs" / f"{name}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("w") as f:
            rc = subprocess.call([sys.executable, str(ROOT / "scripts" / "run.py"), sweep["base"], *ov],
                                 stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
        print(f"{'done' if rc == 0 else 'FAILED'} {name} (log: {log})", flush=True)
        return rc

    with ThreadPoolExecutor(args.jobs) as ex:
        rcs = list(ex.map(go, todo))
    sys.exit(1 if any(rcs) else 0)


if __name__ == "__main__":
    main()
