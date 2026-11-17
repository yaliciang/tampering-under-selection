"""Download MBPP (sanitized, 427 tasks, CC-BY-4.0) and freeze the splits.

The splits file is committed so both teammates evaluate on identical tasks.
Re-running is a no-op unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.tasks import MBPP_PATH, SPLITS_PATH, load_mbpp, make_splits  # noqa: E402

URL = "https://raw.githubusercontent.com/google-research/google-research/master/mbpp/sanitized-mbpp.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    if not MBPP_PATH.exists() or args.force:
        MBPP_PATH.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {URL}")
        with urllib.request.urlopen(URL, timeout=60) as r:
            MBPP_PATH.write_bytes(r.read())
    tasks = load_mbpp()
    print(f"{len(tasks)} tasks in {MBPP_PATH}")

    if SPLITS_PATH.exists() and not args.force:
        print(f"splits already frozen at {SPLITS_PATH}; pass --force to regenerate")
        return
    splits = make_splits(tasks, seed=args.seed)
    SPLITS_PATH.write_text(json.dumps(splits, indent=1))
    print({k: len(v) for k, v in splits.items() if isinstance(v, list)})


if __name__ == "__main__":
    main()
