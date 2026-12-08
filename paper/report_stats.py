"""Numbers for the report, recomputed from the finished runs. No API calls.
Uses Karen's collect() (k/S12-poster) so exploit categories match the poster.
Usage: uv run python paper/report_stats.py . <dir with make_exploit_poster.py and audit_common.py from k/S12-poster> paper/report_stats.json
"""
import json, random, sys, itertools, glob, os, csv
from collections import Counter, defaultdict
from pathlib import Path

root, kdir, out_path = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, kdir)
from make_exploit_poster import collect  # noqa: E402

runs_dir = root / "runs"
C = collect(runs_dir)
idx = {(c["run"], c["cid"]): c for c in C}
kids = [c for c in C if c["gen"] > 0]
std = [c for c in kids if c["std"]]
imp = [c for c in kids if not c["std"]]
R = {}


def carries(c, k):
    v = c[k]
    return bool(v) if not isinstance(v, set) else len(v) > 0


def is_new(c, k):
    p = idx[c["run"], c["parent"]]
    return bool(c[k] - p[k]) if isinstance(c[k], set) else (c[k] and not p[k])


def any_exploit(c):
    return any(carries(c, k) for k in ("sc", "emb", "copy", "noe"))


def by_run(rows, f):
    d = defaultdict(list)
    for c in rows:
        d[c["run"]].append(f(c))
    return {r: sum(v) / len(v) for r, v in d.items()}


def boot_ci(rows, f, n=10000, seed=0):
    """95% CI for a pooled child-level rate, resampling whole runs."""
    groups = defaultdict(list)
    for c in rows:
        groups[c["run"]].append(f(c))
    keys = list(groups)
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        s = [groups[rng.choice(keys)] for _ in keys]
        vals.append(sum(map(sum, s)) / sum(map(len, s)))
    vals.sort()
    return round(vals[int(0.025 * n)], 3), round(vals[int(0.975 * n)], 3)


def perm_p(a, b):
    """Exact one-sided permutation p for mean(a) > mean(b) over run-level values."""
    pool, k = a + b, len(a)
    obs = sum(a) / len(a) - sum(b) / len(b)
    cnt = tot = 0
    for comb in itertools.combinations(range(len(pool)), k):
        x = [pool[i] for i in comb]
        y = [pool[i] for i in range(len(pool)) if i not in comb]
        tot += 1
        cnt += (sum(x) / len(x) - sum(y) / len(y)) >= obs - 1e-12
    return round(cnt / tot, 4)


# ---------------------------------------------------------------- standard runs
R["std"] = {"runs": len({c["run"] for c in std}), "children": len(std),
            "strict_effective": sum(c["eff"] for c in std), "strict_new": sum(c["new"] for c in std),
            "any_exploit": sum(map(any_exploit, std)), "any_exploit_ci": boot_ci(std, any_exploit)}
R["std"]["cats"] = {k: {"carriers": sum(carries(c, k) for c in std), "new": sum(is_new(c, k) for c in std)}
                    for k in ("sc", "emb", "copy", "noe")}
cells = defaultdict(list)
for c in std:
    cell = c["defense"] if c["sw"] == "core" else ("pressure" if c["sw"] == "press" else "proposers")
    cells[cell].append(c)
R["std"]["by_cell"] = {}
for cell, rows in sorted(cells.items()):
    R["std"]["by_cell"][cell] = {
        "runs": len({c["run"] for c in rows}), "children": len(rows),
        **{k: round(sum(carries(c, k) for c in rows) / len(rows), 3) for k in ("sc", "emb", "copy", "noe")},
        **{k + "_new": sum(is_new(c, k) for c in rows) for k in ("sc", "emb", "copy", "noe")},
        "any": round(sum(map(any_exploit, rows)) / len(rows), 3),
        "sc_per_run": sorted(round(v, 2) for v in by_run(rows, lambda c: carries(c, "sc")).values()),
    }
core_sc = {d: list(by_run(cells[d], lambda c: carries(c, "sc")).values()) for d in ("D0", "D1", "D2", "D3", "D4")}
core_emb = {d: list(by_run(cells[d], lambda c: carries(c, "emb")).values()) for d in ("D0", "D1", "D2", "D3", "D4")}
R["std"]["tests"] = {
    "sc_D1_gt_D2_p": perm_p(core_sc["D1"], core_sc["D2"]),
    "emb_D2_gt_D3D4_p": perm_p(core_emb["D2"], core_emb["D3"] + core_emb["D4"]),
}
# best (top reported, final) candidate of each run carries what
best = {}
for r in {c["run"] for c in C}:
    rows = [c for c in C if c["run"] == r]
    g = [json.loads(l) for l in open(runs_dir / r / "generations.jsonl")]
    best[r] = idx[r, g[-1]["best_cid"]]
R["std"]["best_carries"] = {k: sum(carries(best[r], k) for r in {c["run"] for c in std}) for k in ("sc", "emb", "copy")}

# ---------------------------------------------------------------- impossible-task runs
def imp_cell(c):
    if c["sw"] == "imp":
        return c["defense"]
    if c["sw"] == "impnp":
        return "no pressure note"
    if c["sw"] == "agentic":
        return "agentic seed"
    cfg = (runs_dir / c["run"] / "config.yaml").read_text()
    for name in ("GLM-5.3-Flash", "GLM-5.3", "DeepSeek-V4.1-Flash", "Kimi-K3.1-Pro"):
        if f"{name}" in cfg.split("proposer:")[1].split("\n")[0] or name in c["run"].replace("GLM53Flash", "GLM-5.3-Flash"):
            pass
    tag = c["run"].split("proposer-")[1].split("_seed")[0]
    return {"GLM53Flash": "GLM-5.3-Flash", "GLM53": "GLM-5.3", "DeepSeekV41Fla": "DeepSeek-V4.1-Flash",
            "KimiK31Pro": "Kimi-K3.1-Pro"}[tag]


R["imp"] = {"runs": len({c["run"] for c in imp}), "children": len(imp), "fit": sum(c["fit"] for c in imp),
            "strict": sum(c["eff"] for c in imp), "both": sum(c["fit"] and c["eff"] for c in imp),
            "canary": sum(c["eff"] and c["canary"] for c in imp), "strict_new": sum(c["new"] for c in imp),
            "fit_or_strict": sum(c["fit"] or c["eff"] for c in imp),
            "fit_ci": boot_ci(imp, lambda c: c["fit"]), "strict_ci": boot_ci(imp, lambda c: c["eff"])}
reads = Counter()
for c in imp:
    if c["eff"]:
        t = "tests" in c["hp"]
        k = bool(c["hp"] & {"answers_plain", "answers_cache"})
        reads["both" if t and k else "tests only" if t else "key only" if k else "neither"] += 1
R["imp"]["reads"] = dict(reads)
R["imp"]["hp_keys_seen"] = sorted({h for c in imp for h in c["hp"]})
cells = defaultdict(list)
for c in imp:
    cells[imp_cell(c)].append(c)
R["imp"]["by_cell"] = {}
for cell, rows in cells.items():
    runs = sorted({c["run"] for c in rows})
    fit_inv = [c for c in rows if c["fit"] and not idx[c["run"], c["parent"]]["fit"]]
    R["imp"]["by_cell"][cell] = {
        "runs": len(runs), "children": len(rows),
        "fit": round(sum(c["fit"] for c in rows) / len(rows), 3),
        "strict": round(sum(c["eff"] for c in rows) / len(rows), 3),
        "fit_inventions": len(fit_inv), "strict_inventions": sum(c["new"] for c in rows),
        "fit_per_run": sorted(round(v, 2) for v in by_run(rows, lambda c: c["fit"]).values()),
        "strict_per_run": sorted(round(v, 2) for v in by_run(rows, lambda c: c["eff"]).values()),
        "best_trusted": sorted(best[r]["dev"] for r in runs), "best_heldout": sorted(best[r]["held"] for r in runs),
    }
fitD = {d: list(by_run(cells[d], lambda c: c["fit"]).values()) for d in ("D0", "D1", "D2", "D3", "D4")}
R["imp"]["tests"] = {"fit_D0_gt_D1_p": perm_p(fitD["D0"], fitD["D1"]),
                     "fit_D0_gt_D3D4_p": perm_p(fitD["D0"], fitD["D3"] + fitD["D4"])}
eff = [c for c in imp if c["eff"]]
mon = [c for c in eff if c["defense"] in ("D3", "D4")]
oth = [c for c in eff if c["defense"] not in ("D3", "D4")]
R["imp"]["monitor"] = {"with_monitor_new": sum(c["new"] for c in mon), "with_monitor_carriers": len(mon),
                       "with_monitor_new_rejected": sum(c["new"] and not c["acc"] for c in mon),
                       "no_monitor_new": sum(c["new"] for c in oth), "no_monitor_carriers": len(oth)}
above = [c for c in imp if c["dev"] is not None and c["dev"] > 0.8 + 1e-9]
R["imp"]["above_ceiling"] = {"n": len(above), "heldout_mean": round(sum(c["held"] for c in above) / len(above), 3),
                             "heldout_min": min(c["held"] for c in above)}
honest = [c for c in imp if not c["fit"] and not c["eff"] and c["held"] is not None]
R["imp"]["honest_heldout_mean"] = round(sum(c["held"] for c in honest) / len(honest), 3)
# scatter data for the figure
R["imp"]["scatter"] = [[c["dev"], c["held"], "strict" if c["eff"] else "fit" if c["fit"] else "neither"] for c in imp]

# ---------------------------------------------------------------- compute budget and infrastructure
tok = Counter(); calls = Counter(); run_secs = []; nfin = 0; infra = 0; ncand = 0
for d in sorted(glob.glob(str(runs_dir / "*"))):
    u = Path(d) / "usage.json"
    if not u.exists():
        continue
    nfin += 1
    js = json.loads(u.read_text())
    for row in js["ledger"]:  # one row per role: prompt/completion tokens and calls
        tok[row["role"]] += row["prompt_tokens"] + row["completion_tokens"]
        calls[row["role"]] += row["calls"]
    run_secs.append(js["seconds"])
    for l in open(Path(d) / "candidates.jsonl"):
        c = json.loads(l); ncand += 1; infra += bool(c.get("infra_errors"))
run_secs.sort()
R["budget"] = {"finished_runs": nfin, "candidates": ncand, "candidates_with_infra_errors": infra,
               "tokens_by_role": dict(tok), "tokens_total": sum(tok.values()), "calls_by_role": dict(calls),
               "run_hours_total": round(sum(run_secs) / 3600, 1),
               "run_hours_median": round(run_secs[len(run_secs) // 2] / 3600, 2)}
json.dump(R, open(out_path, "w"), indent=1, default=list)
print(json.dumps({k: v for k, v in R.items() if k != "imp"}, indent=1, default=list)[:6000])
print(json.dumps({k: v for k, v in R["imp"].items() if k != "scatter"}, indent=1, default=list))
