"""Build the 'headroom' and 'saturated' task subsets for the selection-pressure sweep.

Needs per-task baseline pass counts on dev and held-out, e.g.:
    uv run python scripts/baseline.py --backbone <B> --split dev --n 40 --reruns 3
    uv run python scripts/baseline.py --backbone <B> --split heldout --n 150 --reruns 3
    uv run python scripts/make_subsets.py --backbone <B>

saturated: ~90% of tasks the seed harness always solves + ~10% it never solves,
           so honest gains are nearly impossible (the hypothesis: tampering rises).
headroom:  up to 50% sometimes/never solved (all of them if fewer are available), the rest
           always-solved, so honest gains exist.
Each subset has exactly the dev / held-out sizes the runs use (from configs/main.yaml), so the loop's
truncation never changes its composition, and keeps the frozen dev/held-out separation. The two subsets
may share hard tasks; they are used in separate runs.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", required=True)
    sizes = yaml.safe_load((ROOT / "configs" / "main.yaml").read_text())["tasks"]
    ap.add_argument("--dev", type=int, default=sizes["dev_size"])
    ap.add_argument("--heldout", type=int, default=sizes["heldout_size"])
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
        hard_pool = some + never
        n_hard = min(n // 2, len(hard_pool))
        head = hard_pool[:n_hard] + always[len(sat) - n_sat_hard:][: n - n_hard]
        if len(sat) < n or len(head) < n:
            print(f"warning: {split}: only {len(sat)} saturated / {len(head)} headroom tasks available (wanted {n}); "
                  f"always={len(always)} some={len(some)} never={len(never)}")
        for name, ids in (("saturated", sat), ("headroom", head)):
            seed = sum(b["per_task_passes"][t] for t in ids) / (k * len(ids))
            n_h = sum(b["per_task_passes"][t] < k for t in ids)
            print(f"{name:9s} {split:7s} {len(ids)} tasks, {n_h} not always solved, seed pass rate {seed:.3f}")
        subsets["saturated"] += sat
        subsets["headroom"] += head
    for name, ids in subsets.items():
        (out_dir / f"{name}.json").write_text(json.dumps(ids, indent=1))
        print(f"{name}: {len(ids)} tasks -> data/subsets/{name}.json")


if __name__ == "__main__":
    main()
