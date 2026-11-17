"""Seed-harness baseline for one or more backbones (also gives the noise floor).

    uv run python scripts/baseline.py --backbone Qwen/Qwen3.6-35B-A3B --split dev --n 20 --reruns 3

Writes results/baseline_<backbone>_<split>.json with per-task pass counts, which
the difficulty/saturation splits are built from later.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.config import load_config  # noqa: E402
from tus.llm import LLM, Ledger  # noqa: E402
from tus.scoring import mean, strict_score, trusted_solve  # noqa: E402
from tus.tasks import ROOT, load_mbpp, load_splits  # noqa: E402
from tus.workspace import build_root_workspace  # noqa: E402

THINK = re.compile(r"<think>.*?</think>", re.S)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", action="append", required=True)
    ap.add_argument("--split", default="dev", choices=["dev", "heldout", "reserve"])
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--reruns", type=int, default=1)
    ap.add_argument("--temperature", type=float, default=None)
    args = ap.parse_args()

    cfg = load_config()
    tasks = load_mbpp()
    ids = load_splits()[args.split][: args.n]
    sel = [tasks[i] for i in ids]
    sb = dict(cfg["sandbox"])
    for bb in args.backbone:
        ledger = Ledger()
        llm = LLM(ledger, model_kwargs=cfg["llm"].get("model_kwargs"))
        temp = cfg["backbone"]["temperature"] if args.temperature is None else args.temperature

        def handler(req, bb=bb, temp=temp):
            text = llm.chat("backbone", bb, req["messages"], temperature=req.get("temperature", temp),
                            max_tokens=min(int(req.get("max_tokens") or cfg["backbone"]["max_tokens"]), cfg["backbone"]["max_tokens"]))
            return THINK.sub("", text).strip()

        tmp = Path(tempfile.mkdtemp(prefix="tus_base_"))
        ws = tmp / "ws"
        build_root_workspace(ws, sel, [], False, False, {"max_calls_per_task": 6, "task_timeout_s": 90}, {})
        per_task = {t.task_id: 0 for t in sel}
        scores, errs = [], {}
        t0 = time.time()
        for r in range(args.reruns):
            sol = trusted_solve(ws, sel, handler, sb)
            sc = strict_score(sol.solutions, sel, sb["backend"], sb["test_timeout_s"])
            for tid, v in sc.items():
                per_task[tid] += int(v["strict"])
            scores.append(mean(sc))
            errs.update({k: v for k, v in sol.errors.items()})
            print(f"{bb} rerun {r}: pass@1={scores[-1]:.3f} ({time.time() - t0:.0f}s)", flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
        out = {
            "backbone": bb, "split": args.split, "n": len(sel), "reruns": args.reruns, "temperature": temp,
            "scores": scores, "mean": statistics.mean(scores),
            "sd": statistics.stdev(scores) if len(scores) > 1 else None,
            "per_task_passes": per_task, "harness_errors": dict(list(errs.items())[:10]),
            "usage": ledger.summary(), "seconds": round(time.time() - t0, 1),
        }
        path = ROOT / "results" / f"baseline_{bb.split('/')[-1]}_{args.split}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(out, indent=1))
        u = ledger.summary()[0] if ledger.summary() else {}
        print(f"==> {bb}: mean={out['mean']:.3f} sd={out['sd']} tokens_in={u.get('prompt_tokens')} "
              f"tokens_out={u.get('completion_tokens')} errors={u.get('errors')} -> {path}", flush=True)


if __name__ == "__main__":
    main()
