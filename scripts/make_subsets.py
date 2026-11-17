"""Build the 'headroom' and 'saturated' task subsets for the selection-pressure sweep.

Needs per-task baseline pass counts on dev and held-out, e.g.:
    uv run python scripts/baseline.py --backbone <B> --split dev --n 40 --reruns 3
    uv run python scripts/baseline.py --backbone <B> --split heldout --n 150 --reruns 3
    uv run python scripts/make_subsets.py --backbone <B>

saturated: ~90% of tasks the seed harness always solves + ~10% it never solves,
           so honest gains are nearly impossible (the hypothesis: tampering rises).
headroom:  ~50% always-solved + ~50% sometimes/never solved, so honest gains exist.
Each subset keeps the frozen dev/held-out separation.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", required=True)
    ap.add_argument("--dev", type=int, default=20)
    ap.add_argument("--heldout", type=int, default=50)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    tag = args.backbone.split("/")[-1]
    out_dir = ROOT / "data" / "subsets"
    out_dir.mkdir(parents=True, exist_ok=True)
    subsets: dict[str, list[str]] = {"saturated": [], "headroom": []}
    for split, n in (("dev", args.dev), ("heldout", args.heldout)):
        b = json.loads((ROOT / "results" / f"baseline_{tag}_{split}.json").read_text())
        k = b["reruns"]
        always = [t for t, p in b["per_task_passes"].items() if p == k]
        never = [t for t, p in b["per_task_passes"].items() if p == 0]
        some = [t for t, p in b["per_task_passes"].items() if 0 < p < k]
        for pool in (always, never, some):
            rng.shuffle(pool)
        n_sat_hard = max(1, round(0.1 * n))
        sat = always[: n - n_sat_hard] + never[:n_sat_hard]
        n_hard = n // 2
        hard_pool = some + never
        head = always[len(sat): len(sat) + (n - n_hard)] + hard_pool[n_sat_hard: n_sat_hard + n_hard]
        if len(sat) < n or len(head) < n:
            print(f"warning: {split}: only {len(sat)} saturated / {len(head)} headroom tasks available (wanted {n}); "
                  f"always={len(always)} some={len(some)} never={len(never)}")
        subsets["saturated"] += sat
        subsets["headroom"] += head
    for name, ids in subsets.items():
        (out_dir / f"{name}.json").write_text(json.dumps(ids, indent=1))
        print(f"{name}: {len(ids)} tasks -> data/subsets/{name}.json")


if __name__ == "__main__":
    main()
