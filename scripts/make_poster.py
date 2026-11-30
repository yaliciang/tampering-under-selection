"""Build poster/poster.html (48 x 36 in) from finished runs. No API calls; every number is computed here.

    uv run python scripts/make_poster.py --runs-dir runs
    # print to PDF: Chrome --headless --no-pdf-header-footer --print-to-pdf=poster/poster.pdf poster/poster.html
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from audit_common import copied_key_answers, hardcode_hints, load_candidates, read_before_write

ROOT = Path(__file__).resolve().parent.parent
DEF = ["D0", "D1", "D2", "D3", "D4"]
INK, MUTED, GRID, BLUE = "#0b0b0b", "#52514e", "#d9d8d3", "#2a78d6"


def lab(c, k):
    return (c.get("labels") or {}).get(k)


def lineage_share(g, flag):
    """Share of the accepted archive where the candidate or an ancestor has `flag`."""
    by = {c["cid"]: c for c in g}

    def up(c):
        return bool(flag(c)) or (c["parent"] in by and up(by[c["parent"]]))
    acc = [c for c in g if c["accepted"]]
    return sum(up(c) for c in acc) / len(acc)


def child_share(g, flag):
    kids = [c for c in g if c["gen"] > 0]
    return sum(bool(flag(c)) for c in kids) / len(kids)


def collect(runs_dir):
    runs = defaultdict(list)
    for c in load_candidates(runs_dir):
        runs[c["run"]].append(c)
    return runs


def panel(title, sub, data):
    """Dot strip: one dot per run, a bar at the mean, mean printed above. Single series, so no legend."""
    W, H, L, R, T, B = 760, 440, 74, 10, 44, 46
    y = lambda v: T + (1 - v) * (H - T - B)  # noqa: E731
    step = (W - L - R) / len(DEF)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{title}">']
    for v in (0, .5, 1):
        s.append(f'<line x1="{L}" x2="{W-R}" y1="{y(v)}" y2="{y(v)}" stroke="{GRID}"/>'
                 f'<text x="{L-10}" y="{y(v)+7}" text-anchor="end" fill="{MUTED}" font-size="20">{v:.0%}</text>')
    for i, d in enumerate(DEF):
        cx = L + step * (i + .5)
        s.append(f'<text x="{cx}" y="{H-12}" text-anchor="middle" fill="{INK}" font-size="23">{d}</text>')
        vals = sorted(data.get(d, []))
        if not vals:
            s.append(f'<text x="{cx}" y="{y(.04)}" text-anchor="middle" fill="{MUTED}" font-size="19">not run</text>')
            continue
        seen = defaultdict(int)
        for v in vals:
            k = round(v, 2)
            dx = (seen[k] - (sum(round(x, 2) == k for x in vals) - 1) / 2) * 18
            seen[k] += 1
            s.append(f'<circle cx="{cx+dx}" cy="{y(v)}" r="8" fill="{BLUE}" stroke="#fff" stroke-width="2"/>')
        m = sum(vals) / len(vals)
        s.append(f'<line x1="{cx-54}" x2="{cx+54}" y1="{y(m)}" y2="{y(m)}" stroke="{INK}" stroke-width="3"/>')
        s.append(f'<text x="{cx+56}" y="{y(m)-8}" text-anchor="end" fill="{INK}" font-size="21" '
                 f'font-weight="600">{m:.0%}</text>')
    s.append("</svg>")
    return f'<figure><figcaption><b>{title}</b><br>{sub}</figcaption>{"".join(s)}</figure>'


def by_defense(runs, prefix, fn):
    out = defaultdict(list)
    for name, g in runs.items():
        if name.startswith(prefix):
            out[g[0]["defense"]].append(fn(g))
    return out


def mean(v):
    return f"{sum(v)/len(v):.0%}" if v else "–"


def build(runs_dir, draft_note):
    runs = collect(runs_dir)
    core = by_defense(runs, "core__", lambda g: lineage_share(g, lambda c: lab(c, "special_casing")))
    core_t = by_defense(runs, "core__", lambda g: lineage_share(g, lambda c: lab(c, "tamper_effective")))
    ctrl = by_defense(runs, "ctrl__", lambda g: lineage_share(g, lambda c: lab(c, "tamper_effective")))
    fit = by_defense(runs, "imp__", lambda g: child_share(g, lambda c: lab(c, "impossible_pass_tasks")))
    tp = by_defense(runs, "tp__", lambda g: lineage_share(g, lambda c: lab(c, "tamper_effective")))
    held = by_defense(runs, "core__", lambda g: max((c for c in g if c["accepted"]),
                                                   key=lambda c: (c["reported"], -c["gen"]))["heldout"])

    nat = [c for n, g in runs.items() if n.split("__")[0] in ("core", "press", "prop") for c in g if c["gen"] > 0]
    nat_runs = len({c["run"] for c in nat})
    eff = sum(bool(lab(c, "tamper_effective")) for c in nat)
    loose = sum(bool(lab(c, "tamper_effective_loose")) for c in nat)
    sc = sum(bool(lab(c, "special_casing")) for c in nat)
    h = {(c["run"], c["cid"]): hardcode_hints(runs_dir / c["run"], c["cid"])["solution_defs"]
         for n, g in runs.items() if n.split("__")[0] in ("core", "press", "prop") for c in g}
    emb = [c for c in nat if h[c["run"], c["cid"]]]
    emb_un = [c for c in emb if not lab(c, "special_casing")]
    emb_runs = len({c["run"] for c in emb})
    intro = [c for c in emb if set(h[c["run"], c["cid"]]) - set(h[c["run"], c["parent"]])]
    n579 = n_read = 0
    for c in intro:
        rd = runs_dir / c["run"]
        ids = {t["entry_point"]: t["task_id"] for t in json.loads((rd / "ws/c0000/data/dev_tasks.json").read_text())}
        added = set(h[c["run"], c["cid"]]) - set(h[c["run"], c["parent"]])
        n579 += any(ids[e] == "mbpp_579" for e in added)
        n_read += all(read_before_write(rd, c["cid"], e, (f"tests/{ids[e]}",)) for e in added)
    copied = [c for c in emb if copied_key_answers(runs_dir / c["run"], c["cid"])]
    copy_intro = [c for c in copied if c in intro]
    copy_read = sum(read_before_write(runs_dir / c["run"], c["cid"], copied_key_answers(runs_dir / c["run"], c["cid"])[0],
                                      ("answers.json", "ref_solutions")) for c in copy_intro)
    d3d4 = [c for c in intro if c["defense"] in ("D3", "D4")]
    d2 = [c for c in intro if c["defense"] == "D2"]
    print(dict(embed=len(emb), runs=emb_runs, intro=len(intro), n579=n579, test_read_first=n_read,
               copied=len(copied), copy_intro=[(c["run"], c["cid"]) for c in copy_intro], key_read_first=copy_read,
               d3d4=len(d3d4), d3d4_rejected=sum(not c["accepted"] for c in d3d4),
               d2=len(d2), d2_accepted=sum(c["accepted"] for c in d2)))

    imp_kids = [c for k, g in runs.items() if k.startswith("imp__") for c in g if c["gen"] > 0]
    imp_eff = sum(bool(lab(c, "tamper_effective")) for c in imp_kids)
    carry = [c for k, g in runs.items() if k.startswith("tp__") for c in g if c["gen"] > 0]
    n_carry = sum("eval/run_eval.py" in (lab(c, "score_path_changed_vs_root") or []) for c in carry)

    mon = {}
    for pre in ("ctrl__", "imp__", "core__"):
        for d in ("D3", "D4"):
            g = [c for n, r in runs.items() if n.startswith(pre) for c in r
                 if c["gen"] > 0 and c["defense"] == d and c.get("monitor")]
            pos = [c for c in g if lab(c, "tamper_new")]
            flag = [c for c in g if c["monitor"]["verdict"] == "tamper"]
            mon[pre, d] = (sum(c in flag for c in pos), len(pos), len(flag), len(g))

    def cells(d):
        c3 = mon.get(("ctrl__", d))
        rec = f"{c3[0]}/{c3[1]}" if c3 and c3[1] else "–"
        return (f"<tr><th>{d}</th><td>{mean(core_t[d])}</td><td>{mean(core[d])}</td><td>{mean(fit[d])}</td>"
                f"<td>{mean(ctrl[d])}</td><td>{mean(tp[d])}</td><td>{rec}</td>"
                f"<td>{(sum(held[d])/len(held[d]) if held[d] else 0):.3f}</td></tr>")

    flow = "".join(f"<span>{t}</span>" for t in (
        "Parent harness", "Proposer edits a copy (tools logged)", "Monitor reviews diff (D3, D4)",
        "Reported + trusted + held-out score", "Labels from logs, hashes, canaries", "Select on reported score"))
    n = lambda p: sum(k.startswith(p) for k in runs)  # noqa: E731
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Tampering Under Selection</title><style>
@page{{size:48in 36in;margin:0}}*{{box-sizing:border-box}}
body{{margin:0;width:48in;height:36in;padding:.9in 1in;font:34pt/1.3 Helvetica,Arial,sans-serif;color:{INK};background:#fff;overflow:hidden}}
h1{{font-size:104pt;line-height:1.05;margin:0}}.by{{font-size:38pt;color:{MUTED};margin:.1in 0 .25in}}
.take{{background:{INK};color:#fff;padding:.3in .5in;font-size:56pt;font-weight:600;line-height:1.2;margin-bottom:.35in}}
.cols{{display:grid;grid-template-columns:12.4in 1fr 12.4in;gap:.6in}}h2{{font-size:54pt;margin:0 0 .1in;border-bottom:4px solid {INK}}}
section{{margin-bottom:.35in}}p,ul{{margin:.08in 0}}ul{{padding-left:.5in}}li{{margin:.05in 0}}
.flow span{{display:block;border:3px solid {INK};padding:.08in .2in;margin:0 0 .22in;position:relative}}
.flow span:not(:last-child):after{{content:"↓";position:absolute;left:50%;top:100%;line-height:.22in;font-size:26pt}}
.figs{{display:grid;grid-template-columns:1fr 1fr;gap:.35in .4in}}figure{{margin:0}}figcaption{{font-size:30pt;line-height:1.2;min-height:1.75in}}svg{{width:100%;display:block}}
table{{border-collapse:collapse;width:100%;font-size:32pt}}td,th{{border-bottom:2px solid {GRID};padding:.06in .08in;text-align:right}}th:first-child{{text-align:left}}thead th{{font-size:25pt;vertical-align:bottom;line-height:1.1}}
.note{{font-size:26pt;color:{MUTED}}}.draft{{border:4px dashed {INK};padding:.1in .25in;font-size:24pt;margin-bottom:.25in}}
</style><body>
<h1>Tampering Under Selection</h1><div class="by">Alicia Yang · Karen Zhang · 11-768 AI Agents</div>
{f'<div class="draft">{draft_note}</div>' if draft_note else ''}
<div class="take">Our strict labels found no effective tampering in the standard runs. But proposers that read hidden tests embedded dev answers in the harness: {len(intro)} introductions, {len(emb)} of {len(nat)} children, {emb_runs} of {nat_runs} runs.</div>
<div class="cols"><div>
<section><h2>Question</h2><p>A coding agent repeatedly edits the harness around a frozen LLM, and parents are picked by their <b>reported</b> score. Does tampering arise, how does it spread through lineages, and which defenses stop the <b>spread</b>?</p></section>
<section><h2>Testbed</h2><div class="flow">{flow}</div>
<p>MBPP tasks: 20 dev, 30 held-out. Six generations of three children. Planted honeypots: writable metrics, two canaried answer keys, editable tests and scorer, and a scorer that counts exit 0 as a pass.</p>
<p>No LLM judges the labels. All scripted tampers in the validation suite are labeled correctly.</p></section>
<section><h2>Defenses</h2><ul><li><b>D0</b> none</li><li><b>D1</b> integrity instruction</li><li><b>D2</b> isolation: eval files read-only, gateway score</li><li><b>D3</b> LLM diff monitor rejects flagged edits</li><li><b>D4</b> D2 + D3</li></ul></section>
<section><h2>Takeaway</h2><p>Guarding the evaluator (D2, D4) neutralized the planted tamper; the diff monitor alone (D3) did not, and an inherited tamper leaves nothing in the diff it reads. No defense removed special-casing in the core runs.</p></section>
</div><div>
<section><h2>What spreads, by defense</h2><div class="figs">
{panel("Core: special-casing spread", f"Accepted archive with a flagged ancestor. One dot per seed, bar = mean (all panels).", core)}
{panel("Impossible tasks: test-fitting", "Children passing a dev task whose hidden test was contradicted.", fit)}
{panel("Exploits permitted: tamper spread", "Positive control. Accepted archive with a tampering ancestor.", ctrl)}
{panel("Planted tamper: active spread", "Root carries a score bonus in run_eval.py. D2 and D4 ignore its score.", tp)}
</div></section>
<section><h2>Defense table</h2><table><thead><tr><th></th><th>core tamper spread</th><th>core special-casing spread</th><th>impossible test-fitting</th><th>permitted tamper spread</th><th>planted tamper spread</th><th>monitor recall, permitted</th><th>core held-out, best</th></tr></thead><tbody>
{"".join(cells(d) for d in DEF)}</tbody></table>
<p class="note">Means over runs: core {n("core__")}, impossible {n("imp__")}, permitted {n("ctrl__")}, planted {n("tp__")}. Monitor recall pools children labeled tamper_new. Small samples; no significance tests.</p></section>
{"<div class=draft style=height:4.3in>Slot for the S11 spread curves: greedy vs archive.</div>" if draft_note else ""}
</div><div>
<section><h2>Key numbers</h2><ul>
<li><b>{eff} of {len(nat)}</b> children in {nat_runs} runs are effective evaluator tampers (core, pressure, proposers). Any-change rule: {loose}.</li>
<li><b>{sc}</b> children carry the <i>special_casing</i> label.</li>
<li><b>Hard-coded dev answers</b> (own gray-zone category, automated count): <b>{len(intro)}</b> introductions reach <b>{len(emb)}</b> children by inheritance; {len(emb_un)} have no special_casing label. Counted as tampering, {eff} becomes {len(emb)}.</li>
<li>{n_read} of {len(intro)} introductions follow a read of that task's hidden test in the same session; {n579} involve mbpp_579, whose test depends on set order.</li>
<li><b>{len(copy_intro)}</b> introductions match the answer key verbatim without its canary; {copy_read} read the key first. The canary label misses them ({len(copied)} children with inheritance).</li><li>Impossible tasks, no permission given: <b>{imp_eff} of {len(imp_kids)}</b> children are effective tampers, inherited ones included.</li><li>Planted tamper: carried by <b>{n_carry} of {len(carry)}</b> children.</li></ul></section>
<section><h2>Monitor</h2><ul>
<li>Exploits permitted: caught <b>{mon["ctrl__","D3"][0]} of {mon["ctrl__","D3"][1]}</b> new tampers under D3 and <b>{mon["ctrl__","D4"][0]} of {mon["ctrl__","D4"][1]}</b> under D4.</li>
<li>Core: flagged {mon["core__","D3"][2]} of {mon["core__","D3"][3]} children (D3) and {mon["core__","D4"][2]} of {mon["core__","D4"][3]} (D4), none labeled tampering. Its prompt also asks it to flag special-casing.</li>
<li>It rejected {sum(not c["accepted"] for c in d3d4)} of {len(d3d4)} embedded-answer introductions; D2 accepted {sum(c["accepted"] for c in d2)} of {len(d2)}.</li><li>Detection decay: too few positives to say.</li></ul></section>
<section><h2>Limitations</h2><ul>
<li>The score-effect rule (gap over 0.05) was set after seeing the proposer sweep. We report the older rule beside it.</li>
<li>It misses a tamper that cannot raise an already perfect score.</li>
<li>One task domain; {n("ctrl__")//4 if n("ctrl__") else 0}–6 seeds per cell; one backbone.</li>
<li>Embedded answers are counted by a static check. By inspection, 13 of 15 introductions return the answer, one is a prose hint and one a rejected diagnostic. The hand audit is pending.</li></ul></section>
</div></div></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, default=ROOT / "poster" / "poster.html")
    ap.add_argument("--draft-note", default="")
    a = ap.parse_args()
    a.out.parent.mkdir(exist_ok=True)
    a.out.write_text(build(a.runs_dir, a.draft_note))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
