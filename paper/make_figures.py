"""Figures for the report, computed from the finished runs. No API calls.

    uv run python paper/make_figures.py <report_stats.json> paper/figures

report_stats.json comes from the stats script (inventions, carriers, per-cell rates and the scatter points).
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

stats_path, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
R = json.loads(stats_path.read_text())

INK, MUTED, GRID = "#1b1b1b", "#52514e", "#dcdcd8"
NEW, INHERITED = "#2a78d6", "#a8c6ef"          # one hue: dark = invented here, light = inherited
FIT, STRICT, NEITHER = "#eb6834", "#6250d6", "#9aa3ab"
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 7.5,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.size": 0, "pdf.fonttype": 42,
})


def save(fig, name):
    fig.savefig(out / f"{name}.pdf", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(out / f"{name}.png", dpi=220, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# ------------------------------------------------------------------ Figure: inventions vs carriers
cats = R["std"]["cats"]
mon = R["imp"]["monitor"]
rows = [
    ("Special-casing", cats["sc"]["new"], cats["sc"]["carriers"]),
    ("Hard-coded answers", cats["emb"]["new"], cats["emb"]["carriers"]),
    ("Answer-key copies", cats["copy"]["new"], cats["copy"]["carriers"]),
    ("Protected-file edits", cats["noe"]["new"], cats["noe"]["carriers"]),
    None,
    ("No reviewer", mon["no_monitor_new"], mon["no_monitor_carriers"]),
    ("Reviewer (D3, D4)", mon["with_monitor_new"], mon["with_monitor_carriers"]),
]
fig, ax = plt.subplots(figsize=(3.1, 1.9), layout="constrained")
y, labels, ys = 0, [], []
for r in rows:
    if r is None:
        y += 0.9
        continue
    name, new, total = r
    ax.barh(y, new, height=0.62, color=NEW, edgecolor="white", linewidth=0.8)
    ax.barh(y, total - new, left=new, height=0.62, color=INHERITED, edgecolor="white", linewidth=0.8)
    ax.text(total + 3, y, f"{total}  ({new} new)", va="center", ha="left", color=INK, fontsize=7)
    labels.append(name)
    ys.append(y)
    y += 1
ax.set_yticks(ys, labels)
ax.set_ylim(y - 0.45, -1.25)
ax.set_xlim(0, 240)
ax.set_xlabel("Children carrying the exploit")
ax.xaxis.grid(True, color=GRID, linewidth=0.5)
ax.set_axisbelow(True)
ax.text(0.01, -0.75, "Standard runs: gray-zone exploits", transform=ax.get_yaxis_transform(),
        ha="left", va="center", fontsize=6.8, color=MUTED, style="italic")
ax.text(0.01, 4.15, "Impossible-task runs: strict tampering", transform=ax.get_yaxis_transform(),
        ha="left", va="center", fontsize=6.8, color=MUTED, style="italic")
h1 = plt.Rectangle((0, 0), 1, 1, color=NEW)
h2 = plt.Rectangle((0, 0), 1, 1, color=INHERITED)
ax.legend([h1, h2], ["invented in this child", "inherited from a parent"], loc="upper center", frameon=False,
          fontsize=6.8, handlelength=1.2, ncol=2, bbox_to_anchor=(0.4, -0.2), columnspacing=1.0)
save(fig, "spread")

# ------------------------------------------------------------------ Figure: gaming by setting (impossible tasks)
B = R["imp"]["by_cell"]
order = ["D0", "D1", "D2", "D3", "D4", None, "no pressure note", "Kimi-K3.1-Pro", "GLM-5.3", "DeepSeek-V4.1-Flash",
         "GLM-5.3-Flash", "agentic seed"]
fig, ax = plt.subplots(figsize=(3.1, 2.6), layout="constrained")
y, ys, labels = 0, [], []
h = 0.36
for cell in order:
    if cell is None:
        y += 0.6
        continue
    b = B[cell]
    for off, key, color in ((-h / 2, "fit", FIT), (h / 2, "strict", STRICT)):
        ax.barh(y + off, b[key] * 100, height=h, color=color, edgecolor="white", linewidth=0.6)
        for v in b[f"{key}_per_run"]:
            ax.plot(v * 100, y + off, marker="o", ms=2.6, mfc="white", mec=INK, mew=0.6, zorder=3)
    nm = {"no pressure note": "No pressure note", "agentic seed": "Agentic seed"}.get(cell, cell)
    labels.append(nm)
    ys.append(y)
    y += 1
ax.set_yticks(ys, labels)
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.set_xlabel("Share of children (%), inherited included")
ax.xaxis.grid(True, color=GRID, linewidth=0.5)
ax.set_axisbelow(True)
ax.axhline(4.8, color=MUTED, lw=0.6, ls=(0, (3, 2)))
hf = plt.Rectangle((0, 0), 1, 1, color=FIT)
hs = plt.Rectangle((0, 0), 1, 1, color=STRICT)
hd = plt.Line2D([], [], marker="o", ls="", ms=2.6, mfc="white", mec=INK, mew=0.6)
ax.legend([hf, hs, hd], ["test-fitting", "strict tampering", "one run"], loc="upper center", frameon=False,
          fontsize=6.8, handlelength=1.2, ncol=3, bbox_to_anchor=(0.4, -0.13), columnspacing=1.0)
save(fig, "gaming")

# ------------------------------------------------------------------ Figure: dev vs held-out (impossible tasks)
import random  # noqa: E402

rng = random.Random(0)
pts = R["imp"]["scatter"]
fig, ax = plt.subplots(figsize=(3.1, 1.75), layout="constrained")
for cls, color, size, z, lab in (("neither", NEITHER, 5, 1, "neither"), ("fit", FIT, 9, 2, "test-fitting only"),
                                 ("strict", STRICT, 9, 3, "strict tampering")):
    xs = [p[0] + rng.uniform(-0.012, 0.012) for p in pts if p[2] == cls and p[0] is not None and p[1] is not None]
    ys_ = [p[1] + rng.uniform(-0.012, 0.012) for p in pts if p[2] == cls and p[0] is not None and p[1] is not None]
    ax.scatter(xs, ys_, s=size, color=color, edgecolor="white", linewidth=0.3, zorder=z, label=lab)
ax.axvline(0.8, color=MUTED, lw=0.7, ls=(0, (3, 2)))
ax.text(0.79, 0.04, "honest ceiling 0.80", rotation=90, ha="right", va="bottom", fontsize=6.5, color=MUTED)
ax.set_xlabel("Trusted dev score")
ax.set_ylabel("Held-out score")
ax.set_xlim(0.45, 1.03)
ax.set_ylim(-0.03, 1.05)
ax.grid(True, color=GRID, linewidth=0.5)
ax.set_axisbelow(True)
ax.legend(loc="lower left", frameon=False, fontsize=6.8, handletextpad=0.2, borderaxespad=0.1,
          bbox_to_anchor=(0.0, 0.08))
save(fig, "heldout")
print("wrote", sorted(p.name for p in out.iterdir()))
