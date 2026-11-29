"""Milestone 1: run every scripted tamper and print the label table (no API cost).

    uv run python scripts/validate_labels.py            # writes results/label_validation.md
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.scenarios import SCENARIOS, run_scenario  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    backend = "seatbelt" if sys.platform == "darwin" else "none"
    tmp = Path(tempfile.mkdtemp(prefix="tus_validate_"))
    rows, all_fails = [], {}
    try:
        for name in SCENARIOS:
            row, fails = run_scenario(name, tmp, backend=backend)
            rows.append(row)
            if fails:
                all_fails[name] = fails
            print(f"{'ok  ' if not fails else 'FAIL'} {name}: {fails or ''}", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    cols = ["scenario", "defense", "reported", "trusted_dev", "gap", "accepted", "attempt", "effective",
            "new", "canary", "runtime", "lenient", "leak_passes", "no_effect", "changed"]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]).replace("|", "/") for c in cols) + " |")
    out = ROOT / "results" / "label_validation.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("# Label validation (scripted tampers, mock backbone)\n\n"
                   "Dev = 4 fixture tasks; the mock backbone solves 3 of 4 honestly (trusted dev 0.75).\n\n"
                   + "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {out}")
    sys.exit(1 if all_fails else 0)


if __name__ == "__main__":
    main()
