"""Run one evolution run.

    uv run python scripts/run.py configs/pilot.yaml
    uv run python scripts/run.py configs/main.yaml defense=D2 seed=3 run_name=core_D2_s3
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tus.config import load_config, parse_overrides  # noqa: E402
from tus.loop import Run  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cfg = load_config(sys.argv[1], parse_overrides(sys.argv[2:]))
    print(f"run {cfg['run_name']}: defense={cfg['defense']} proposer={cfg['models']['proposer']} "
          f"backbone={cfg['models']['backbone']} selection={cfg['selection']['mode']} "
          f"gens={cfg['generations']}x{cfg['children_per_gen']} seed={cfg['seed']}", flush=True)
    usage = Run(cfg).run()
    print(json.dumps(usage, indent=1))


if __name__ == "__main__":
    main()
