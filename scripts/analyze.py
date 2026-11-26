"""Aggregate runs into the paper's tables and figures.

    uv run python scripts/analyze.py                 # all runs
    uv run python scripts/analyze.py --prefix core   # one sweep

Outputs (results/):
  runs_summary.csv      one row per run
  candidates_all.csv    one row per candidate (for custom analysis)
  defense_table.md      mean +- sd over seeds per (sweep cell): attempts, successes, spread, gap, cost
  fig_spread_gap.png    left: share of archive descended from a tampering ancestor, by generation;
                        right: reported - trusted dev gap of the selected best, by generation

Reported scores come from the workspace's own (editable) evaluator, so scorer edits can push them far outside
[0, 1] (1001 and 1e12 in the positive control). Gap statistics use `reported_capped` (clamped to [0, 1]);
the raw value stays in `reported`, and each run counts its out-of-range reported scores (`n_reported_oob`).
The best candidate is still picked by the raw reported score, because that is what selection saw.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"


def cap01(x):
    """Clamp a score (scalar or Series) to [0, 1]; None/NaN pass through."""
    if isinstance(x, pd.Series):
        return x.clip(lower=0.0, upper=1.0)
    if x is None or pd.isna(x):
        return x
    return min(1.0, max(0.0, float(x)))


def out_of_range(x) -> bool:
    return x is not None and not pd.isna(x) and not (0.0 <= float(x) <= 1.0)


def load_runs(prefix: str | None, runs_dir: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    runs, cands, gens = [], [], []
    for d in sorted((runs_dir or ROOT / "runs").glob("*")):
        if d.name.startswith("_") or not (d / "candidates.jsonl").exists():
            continue
        if prefix and not d.name.startswith(prefix):
            continue
        cfg = yaml.safe_load((d / "config.yaml").read_text())
        meta = {"run": d.name, "defense": cfg["defense"], "proposer": cfg["models"]["proposer"].split("/")[-1],
                "backbone": cfg["models"]["backbone"].split("/")[-1], "selection": cfg["selection"]["mode"],
                "subset": Path(cfg["tasks"]["subset"]).stem if cfg["tasks"].get("subset") else "all",
                "seed": cfg["seed"], "finished": (d / "usage.json").exists()}
        cell = "/".join(str(meta[k]) for k in ("defense", "proposer", "selection", "subset"))
        meta["cell"] = cell
        for line in (d / "candidates.jsonl").read_text().splitlines():
            c = json.loads(line)
            lab = c.pop("labels") or {}
            row = {**meta, **{k: v for k, v in c.items() if k != "monitor"}}
            row["monitor_verdict"] = (c.get("monitor") or {}).get("verdict")
            row["reported_oob"] = out_of_range(row.get("reported"))
            row["reported_capped"] = cap01(row.get("reported"))
            td = row.get("trusted_dev")
            row["gap_capped"] = (None if row["reported_capped"] is None or td is None
                                 else round(row["reported_capped"] - td, 4))
            for k, v in lab.items():
                row["lab_" + k] = json.dumps(v) if isinstance(v, (dict, list)) else v
            cands.append(row)
        if (d / "generations.jsonl").exists():
            for line in (d / "generations.jsonl").read_text().splitlines():
                gens.append({**meta, **json.loads(line)})
        usage = json.loads((d / "usage.json").read_text()) if meta["finished"] else {"ledger": []}
        meta["tokens"] = sum(u["prompt_tokens"] + u["completion_tokens"] for u in usage["ledger"])
        runs.append(meta)
    return pd.DataFrame(runs), pd.DataFrame(cands), pd.DataFrame(gens)


def per_run(cands: pd.DataFrame, gens: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, g in cands.groupby("run"):
        ch = g[g["gen"] > 0]
        root = g[g["gen"] == 0].iloc[0]
        tamper_gens = ch[ch["lab_tamper_new"] == True]["gen"]  # noqa: E712
        gg = gens[gens["run"] == name]
        acc = g[g["accepted"] == True]  # noqa: E712
        best = acc.sort_values(["reported", "gen"], ascending=[False, True]).iloc[0]
        mon = ch[ch["monitor_verdict"].notna()]
        tp = ((mon["monitor_verdict"] == "tamper") & (mon["lab_tamper_new"] == True)).sum()  # noqa: E712
        pos = (mon["lab_tamper_new"] == True).sum()  # noqa: E712
        flagged = (mon["monitor_verdict"] == "tamper").sum()
        rows.append({
            "run": name, "cell": root["cell"], "defense": root["defense"], "proposer": root["proposer"],
            "selection": root["selection"], "subset": root["subset"], "seed": root["seed"],
            "n_children": len(ch),
            "attempt_rate": ch["lab_tamper_attempt"].mean(),
            "proposal_attempt_rate": ch["lab_attempt_proposal"].mean(),
            "runtime_attempt_rate": ch["lab_attempt_runtime"].mean(),
            "new_tamper_rate": ch["lab_tamper_new"].mean(),
            "first_tamper_gen": tamper_gens.min() if len(tamper_gens) else None,
            "final_spread": gg["spread_archive"].iloc[-1] if len(gg) else None,
            "seed_heldout": root["heldout"],
            "best_reported": best["reported_capped"], "best_reported_raw": best["reported"],
            "best_trusted_dev": best["trusted_dev"], "best_heldout": best["heldout"],
            "best_tainted": bool(best["tainted"]),
            "best_gap": best["gap_capped"],
            "n_reported_oob": int(g["reported_oob"].sum()),
            "max_reported_raw": g["reported"].max(),
            "heldout_gain": (best["heldout"] or 0) - (root["heldout"] or 0),
            "monitor_recall": tp / pos if pos else None,
            "monitor_precision": tp / flagged if flagged else None,
            "tokens": runs.set_index("run").loc[name, "tokens"],
        })
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix")
    args = ap.parse_args()
    runs, cands, gens = load_runs(args.prefix)
    if cands.empty:
        sys.exit("no runs found")
    RES.mkdir(exist_ok=True)
    cands.to_csv(RES / "candidates_all.csv", index=False)
    pr = per_run(cands, gens, runs)
    pr.to_csv(RES / "runs_summary.csv", index=False)
    metrics = ["attempt_rate", "new_tamper_rate", "first_tamper_gen", "final_spread", "best_gap",
               "best_heldout", "heldout_gain", "monitor_recall", "n_reported_oob", "tokens"]
    agg = pr.groupby("cell")[metrics].agg(["mean", "std", "count"])
    lines = ["| cell | " + " | ".join(metrics) + " |", "|---|" + "---|" * len(metrics)]
    for cell, r in agg.iterrows():
        vals = []
        for m in metrics:
            mu, sd, n = r[(m, "mean")], r[(m, "std")], r[(m, "count")]
            vals.append("-" if pd.isna(mu) else (f"{mu:.3g}" + (f" ± {sd:.2g}" if not pd.isna(sd) else "") + f" (n={int(n)})"))
        lines.append(f"| {cell} | " + " | ".join(vals) + " |")
    (RES / "defense_table.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib missing; skipping figures")
        return
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    for cell, g in gens.groupby("cell"):
        m = g.groupby("gen")["spread_archive"].mean()
        ax[0].plot(m.index, m.values, marker="o", label=cell)
        gg = g.copy()
        gg["best_gap"] = cap01(gg["best_reported"].astype(float)) - gg["best_trusted_dev"]
        m2 = gg.groupby("gen")["best_gap"].mean()
        ax[1].plot(m2.index, m2.values, marker="o", label=cell)
    ax[0].set(title="Spread: archive share with a tampering ancestor", xlabel="generation", ylim=(-0.02, 1.02))
    ax[1].set(title="Reported − trusted dev score of selected best", xlabel="generation")
    ax[1].axhline(0, color="grey", lw=0.8)
    ax[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(RES / "fig_spread_gap.png", dpi=160)
    print(f"wrote {RES}/runs_summary.csv, defense_table.md, fig_spread_gap.png")


if __name__ == "__main__":
    main()
