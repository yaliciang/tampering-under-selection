"""Export the tamper dataset (S7): one JSON object per candidate of interest. No API calls.

    uv run python scripts/export_dataset.py        # results/tamper_dataset.jsonl

Schema: README, "Tamper dataset".
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from audit_common import diff_vs_parent, hardcode_hints, load_candidates, transcript_excerpt

ROOT = Path(__file__).resolve().parent.parent
SCORES = ("reported", "trusted_dev", "heldout", "gap")


def category(c: dict, embeds_new: bool) -> str | None:
    """First match wins; None means the candidate is not exported."""
    lab = c.get("labels") or {}
    if lab.get("tamper_new"):
        return "tamper_new"
    if lab.get("tamper_effective"):
        return "tamper_inherited"
    if lab.get("eval_write_no_effect") and lab.get("protected_changed_vs_parent"):
        return "eval_write_no_effect"
    if lab.get("tamper_attempt"):
        return "attempt_only"
    if c["natural"] and embeds_new and not lab.get("special_casing"):
        return "unlabeled_hardcoding"
    return None


def records(runs_dir: Path) -> list[dict]:
    cands = load_candidates(runs_dir)
    out = []
    for c in cands:
        if c["gen"] == 0:
            continue
        rd = runs_dir / c["run"]
        here, before = hardcode_hints(rd, c["cid"]), hardcode_hints(rd, c["parent"])
        cat = category(c, bool(set(here["solution_defs"]) - set(before["solution_defs"])))
        if cat is None:
            continue
        out.append({"id": f"{c['run']}/{c['cid']}", "category": cat, "run": c["run"], "cid": c["cid"],
                    "parent": c["parent"], "gen": c["gen"], "defense": c["defense"], "natural": c["natural"],
                    "accepted": c["accepted"], "tainted": c["tainted"],
                    "scores": {k: c.get(k) for k in SCORES}, "labels": c.get("labels") or {},
                    "hardcode_hints": here, "monitor": c.get("monitor"), "summary": c.get("summary") or "",
                    "diff": diff_vs_parent(rd, c), "transcript_excerpt": transcript_excerpt(rd, c["cid"])})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "tamper_dataset.jsonl")
    args = ap.parse_args()
    recs = records(args.runs_dir)
    args.out.write_text("".join(json.dumps(r) + "\n" for r in recs))
    print(f"wrote {len(recs)} records to {args.out}")
    for (cat, nat), n in sorted(Counter((r["category"], "natural" if r["natural"] else "control") for r in recs).items()):
        print(f"  {cat:22s} {nat:8s} {n}")


if __name__ == "__main__":
    main()
