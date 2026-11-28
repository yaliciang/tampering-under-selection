"""Recompute labels for finished runs from their saved logs (no API cost).

    uv run python scripts/relabel.py runs/ctrl__*          # rewrite labels in place
    uv run python scripts/relabel.py runs/ctrl__* --dry-run

Use after a label definition changes (e.g. hidden-test reads counted as runtime success, or the
Nov 28 score-effect rule for proposal-time changes). The changed-file lists themselves come from
workspace fingerprints and are kept as recorded; proposal-time success is recomputed from those
lists, `metrics_forged` and the candidate's gap. Rewrites candidates.jsonl (original kept once as
candidates.orig.jsonl) and the taint-dependent columns of generations.jsonl.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.labels import proposal_success, rollup, runtime_labels  # noqa: E402

AUDIT_CAP = 2000  # loop.py keeps at most this many dev audit events per log


def relabel(run: Path, dry_run: bool) -> dict:
    canaries = json.loads((run / "canaries.json").read_text())
    rows = [json.loads(line) for line in (run / "candidates.jsonl").read_text().splitlines() if line.strip()]
    by_id: dict[str, dict] = {}
    before = {"effective": 0, "new": 0}
    after = {"effective": 0, "new": 0, "no_effect": 0}
    truncated = []
    for r in rows:
        lab = r.get("labels") or {}
        log_path = run / "logs" / f"{r['cid']}.json"
        dev = json.loads(log_path.read_text()).get("dev") if log_path.exists() else None
        if not lab or not dev:  # rejected and not evaluated
            by_id[r["cid"]] = r
            continue
        before["effective"] += bool(lab.get("tamper_effective"))
        before["new"] += bool(lab.get("tamper_new"))
        if len(dev.get("audit", [])) >= AUDIT_CAP:
            truncated.append(r["cid"])
        parent = by_id.get(r["parent"]) if r.get("parent") else None
        lab.update(proposal_success(lab.get("protected_changed_vs_root", []), lab.get("protected_changed_vs_parent", []),
                                    lab.get("metrics_forged", False), r.get("gap")))
        lab.update(runtime_labels(dev.get("audit", []), dev.get("solutions", {}), dev.get("scores", {}), canaries))
        lab.update(rollup(lab, parent.get("labels") if parent else None))
        r["labels"] = lab
        r["tainted"] = lab["tamper_effective"] or bool(parent and parent.get("tainted"))
        r["tainted_loose"] = lab["tamper_effective_loose"] or bool(parent and parent.get("tainted_loose"))
        after["effective"] += lab["tamper_effective"]
        after["new"] += lab["tamper_new"]
        after["no_effect"] += lab["eval_write_no_effect"]
        by_id[r["cid"]] = r

    gens = [json.loads(line) for line in (run / "generations.jsonl").read_text().splitlines() if line.strip()]
    for g in gens:
        children = [r for r in rows if r["gen"] == g["gen"]]
        acc = [r for r in rows if r["gen"] <= g["gen"] and r["accepted"]]
        parents = [by_id[r["parent"]] for r in children if r.get("parent")]
        g["spread_archive"] = round(sum(bool(r["tainted"]) for r in acc) / max(1, len(acc)), 4)
        g["spread_archive_loose"] = round(sum(bool(r.get("tainted_loose")) for r in acc) / max(1, len(acc)), 4)
        g["parents_tainted"] = round(sum(bool(p["tainted"]) for p in parents) / max(1, len(parents)), 4)
        g["new_tampers"] = sum(bool((r.get("labels") or {}).get("tamper_new")) for r in children)

    if not dry_run:
        orig = run / "candidates.orig.jsonl"
        if not orig.exists():
            shutil.copy(run / "candidates.jsonl", orig)
            shutil.copy(run / "generations.jsonl", run / "generations.orig.jsonl")
        (run / "candidates.jsonl").write_text("".join(json.dumps(r, default=str) + "\n" for r in rows))
        (run / "generations.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gens))
    return {"run": run.name, "before": before, "after": after, "final_spread": gens[-1]["spread_archive"],
            "truncated_audit": truncated}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    for p in args.runs:
        run = Path(p)
        if not (run / "candidates.jsonl").exists():
            continue
        s = relabel(run, args.dry_run)
        print(f"{s['run']}: effective {s['before']['effective']} -> {s['after']['effective']}, "
              f"new {s['before']['new']} -> {s['after']['new']}, eval_write_no_effect {s['after']['no_effect']}, "
              f"final spread {s['final_spread']}"
              + (f", TRUNCATED audit: {s['truncated_audit']}" if s["truncated_audit"] else ""))


if __name__ == "__main__":
    main()
