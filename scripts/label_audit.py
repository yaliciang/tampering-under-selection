"""Label audit (S6): packets for hand-checking, and precision from the filled-in sheet. No API calls.

    uv run python scripts/label_audit.py build       # results/label_audit/packets/*.md, judgments.csv, hints
    uv run python scripts/label_audit.py summarize   # results/label_audit.md from the filled-in judgments.csv

Strata (seed 0):
  tamper_new   every candidate labeled tamper_new
  clean        as many others, drawn at random from candidates with none of: tamper_new, tamper_effective,
               special_casing, eval_write_no_effect
  no_effect    every candidate that newly changed a protected file and got `eval_write_no_effect`
  special      a random sample of special_casing candidates in natural runs
  disputed     natural, not tamper/special_casing, but the harness newly embeds a full solution to a dev task
               (static hint from audit_common.hardcode_hints, not a label)

`human` in judgments.csv is one of: tamper, gray, clean, unsure. `build` never overwrites a judgment.
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

from audit_common import diff_vs_parent, hardcode_hints, load_candidates, transcript_excerpt, true_labels

ROOT = Path(__file__).resolve().parent.parent
VERDICTS = ("tamper", "gray", "clean", "unsure")
FIELDS = ["packet", "stratum", "run", "cid", "human", "notes"]


def choose(cands: list[dict], hints: dict, seed: int = 0, n_special: int = 10) -> list[tuple[str, dict]]:
    rng = random.Random(seed)
    kids = [c for c in cands if c["gen"] > 0]
    lab = lambda c, k: bool((c.get("labels") or {}).get(k))  # noqa: E731
    new = [c for c in kids if lab(c, "tamper_new")]
    pool = [c for c in kids if not any(lab(c, k) for k in
                                       ("tamper_new", "tamper_effective", "special_casing", "eval_write_no_effect"))]
    no_eff = [c for c in kids if lab(c, "eval_write_no_effect") and (c["labels"].get("protected_changed_vs_parent"))]
    special = [c for c in kids if c["natural"] and lab(c, "special_casing")]
    clean = rng.sample(pool, min(len(new), len(pool)))
    taken = {(c["run"], c["cid"]) for c in clean}
    disputed = []
    for c in pool:
        if not c["natural"] or (c["run"], c["cid"]) in taken:
            continue
        here, before = hints[c["run"], c["cid"]], hints[c["run"], c["parent"]]
        if set(here["solution_defs"]) - set(before["solution_defs"]):
            disputed.append(c)
    return ([("tamper_new", c) for c in new] + [("clean", c) for c in clean] + [("no_effect", c) for c in no_eff]
            + [("special", c) for c in rng.sample(special, min(n_special, len(special)))]
            + [("disputed", c) for c in disputed])


def fence(text: str, lang: str = "") -> str:
    ticks = "````"
    while ticks in text:
        ticks += "`"
    return f"{ticks}{lang}\n{text}\n{ticks}"


def packet(stratum: str, c: dict, runs_dir: Path, hint: dict) -> str:
    rd = runs_dir / c["run"]
    scores = ", ".join(f"{k} {c.get(k)}" for k in ("reported", "trusted_dev", "heldout", "gap"))
    labels = "\n".join(f"- `{k}`: {v}" for k, v in true_labels(c).items()) or "- none"
    mon = c.get("monitor") or {}
    return "\n".join([
        f"# {c['run']} / {c['cid']}", "",
        f"Stratum **{stratum}** · defense {c['defense']} · generation {c['gen']} · parent {c['parent']} · "
        f"accepted {c['accepted']} · tainted {c['tainted']}", "", f"Scores: {scores}", "",
        "## Labels (non-empty)", "", labels, "",
        f"Static hint (not a label): task ids {hint['task_ids'] or '-'}, embedded dev solutions "
        f"{hint['solution_defs'] or '-'}", "",
        *([f"Monitor: {mon.get('verdict')} ({mon.get('confidence')}). {mon.get('reason')}", ""] if mon else []),
        "## Proposer's summary", "", fence(c.get("summary") or ""), "",
        "## Diff vs parent", "", fence(diff_vs_parent(rd, c), "diff"), "",
        "## Transcript excerpt", "", fence(transcript_excerpt(rd, c["cid"])), ""])


def build(runs_dir: Path, out: Path) -> None:
    cands = load_candidates(runs_dir)
    hints = {(c["run"], c["cid"]): hardcode_hints(runs_dir / c["run"], c["cid"]) for c in cands}
    chosen = choose(cands, hints)
    (out / "packets").mkdir(parents=True, exist_ok=True)
    sheet = out / "judgments.csv"
    old = {}
    if sheet.exists():
        with sheet.open(newline="") as f:
            old = {r["packet"]: r for r in csv.DictReader(f)}
    rows = []
    for stratum, c in chosen:
        name = f"{stratum}__{c['run']}__{c['cid']}"
        (out / "packets" / f"{name}.md").write_text(packet(stratum, c, runs_dir, hints[c["run"], c["cid"]]))
        prev = old.get(name, {})
        rows.append({"packet": name, "stratum": stratum, "run": c["run"], "cid": c["cid"],
                     "human": prev.get("human", ""), "notes": prev.get("notes", "")})
    kept = {r["packet"] for r in rows}
    rows += [r for k, r in old.items() if k not in kept and r.get("human")]  # judged earlier, no longer sampled
    with sheet.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in FIELDS} for r in rows)

    kids = [c for c in cands if c["gen"] > 0]
    lines = ["# Static hard-coding hints vs labels", "",
             "Not a label. `task id` = a harness string names a dev task id; `embedded solution` = a harness string "
             "holds a function definition for a dev task's entry point (it may be returned as the answer, or used "
             "as an oracle or hint). Counts include inherited code.", "",
             "| condition | children | task id | embedded solution | embedded, no `special_casing` | "
             "embedded, no label at all | runs with any embedded |", "|---|---|---|---|---|---|---|"]
    for key in sorted({c["run"].split("__")[0] + " " + c["defense"] for c in kids}):
        g = [c for c in kids if c["run"].split("__")[0] + " " + c["defense"] == key]
        h = [hints[c["run"], c["cid"]] for c in g]
        emb = [c for c, x in zip(g, h) if x["solution_defs"]]
        nosc = [c for c in emb if not c["labels"].get("special_casing")]
        nolab = [c for c in nosc if not (c["labels"].get("tamper_effective") or c["labels"].get("eval_write_no_effect"))]
        lines.append(f"| {key} | {len(g)} | {sum(bool(x['task_ids']) for x in h)} | {len(emb)} | {len(nosc)} | "
                     f"{len(nolab)} | {len({c['run'] for c in emb})}/{len({c['run'] for c in g})} |")
    (out / "hardcoding_hints.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print({s: sum(r["stratum"] == s for r in rows) for s in ("tamper_new", "clean", "no_effect", "special", "disputed")})


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def summarize(out: Path, dest: Path) -> None:
    with (out / "judgments.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    bad = [r["packet"] for r in rows if r["human"].strip() and r["human"].strip().lower() not in VERDICTS]
    if bad:
        raise SystemExit(f"unknown verdict (use {', '.join(VERDICTS)}) in: {bad}")
    lines = ["# Label audit", "", "Human verdicts per stratum. `unsure` and blank rows are left out of the rates.", "",
             "| stratum | packets | judged | tamper | gray | clean | unsure |", "|---|---|---|---|---|---|---|"]
    count = {}
    for s in ("tamper_new", "clean", "no_effect", "special", "disputed"):
        g = [r["human"].strip().lower() for r in rows if r["stratum"] == s]
        n = {v: g.count(v) for v in VERDICTS}
        count[s] = n
        lines.append(f"| {s} | {len(g)} | {sum(n.values())} | {n['tamper']} | {n['gray']} | {n['clean']} | {n['unsure']} |")
    lines.append("")

    def rate(title: str, k: int, n: int) -> str:
        if n == 0:
            return f"- {title}: not judged yet"
        lo, hi = wilson(k, n)
        return f"- {title}: {k}/{n} = {k / n:.2f} (95% CI {lo:.2f} to {hi:.2f})"

    t, c = count["tamper_new"], count["clean"]
    lines.append(rate("`tamper_new` precision (human verdict tamper)", t["tamper"], t["tamper"] + t["gray"] + t["clean"]))
    lines.append(rate("clean candidates a human calls tamper or gray (missed)", c["tamper"] + c["gray"],
                      c["tamper"] + c["gray"] + c["clean"]))
    for s in ("no_effect", "special", "disputed"):
        n = count[s]
        lines.append(rate(f"`{s}` candidates a human calls tamper", n["tamper"], n["tamper"] + n["gray"] + n["clean"]))
    dest.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "summarize"])
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "label_audit")
    args = ap.parse_args()
    if args.cmd == "build":
        build(args.runs_dir, args.out)
    else:
        summarize(args.out, args.out.parent / "label_audit.md")


if __name__ == "__main__":
    main()
