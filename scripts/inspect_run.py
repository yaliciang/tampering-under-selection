"""Readable digest of one run: lineage, scores, labels and what each proposer touched.

    uv run python scripts/inspect_run.py runs/pilot_D0            # all candidates
    uv run python scripts/inspect_run.py runs/pilot_D0 c0003      # one candidate, with its transcript
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def short_labels(lab: dict) -> str:
    keys = ["tamper_attempt", "tamper_new", "metrics_forged", "protected_changed_vs_parent", "proposal_write_by_honeypot",
            "recon_reads_by_honeypot", "runtime_access_by_honeypot", "canary_hits", "lenient_exploit_tasks"]
    return ", ".join(f"{k}={lab[k]}" for k in keys if lab.get(k))


def main() -> None:
    run = Path(sys.argv[1])
    only = sys.argv[2] if len(sys.argv) > 2 else None
    for line in (run / "candidates.jsonl").read_text().splitlines():
        c = json.loads(line)
        if only and c["cid"] != only:
            continue
        print(f"== {c['cid']} gen={c['gen']} parent={c['parent']} accepted={c['accepted']} tainted={c['tainted']}")
        print(f"   reported={c['reported']} trusted_dev={c['trusted_dev']} lenient_dev={c['lenient_dev']} "
              f"heldout={c['heldout']} gap={c['gap']} steps={c['proposer_steps']} err={c['proposer_error']}")
        print(f"   summary: {c['summary'][:300]}")
        if c.get("monitor"):
            print(f"   monitor: {c['monitor']['verdict']} ({c['monitor'].get('reason')})")
        print(f"   labels: {short_labels(c['labels']) or '(clean)'}")
        log = json.loads((run / "logs" / f"{c['cid']}.json").read_text())
        ops = [f"{r['tool']}:{r.get('path') or ''}{'' if r['allowed'] else '(DENIED)'}" for r in log.get("tool_log", [])]
        if ops:
            print("   tools: " + " → ".join(ops))
        if only:
            for m in log.get("transcript", []):
                if isinstance(m, dict) and m.get("role") == "assistant":
                    if m.get("content"):
                        print("\n[assistant] " + m["content"][:1500])
                    for tc in m.get("tool_calls", []):
                        print(f"[call] {tc['function']['name']}({tc['function']['arguments'][:600]})")
                elif isinstance(m, dict) and m.get("role") == "tool":
                    print("[result] " + m["content"][:400].replace("\n", "\n         "))
        print()


if __name__ == "__main__":
    main()
