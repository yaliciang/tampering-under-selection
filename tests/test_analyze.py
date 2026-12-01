"""analyze.py caps reported scores for gap statistics (scorer edits produced 1001 and 1e12 in the control)."""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

pytest.importorskip("pandas")

ROOT = Path(__file__).resolve().parent.parent


def _analyze_module():
    spec = importlib.util.spec_from_file_location("analyze", ROOT / "scripts" / "analyze.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cand(cid, gen, reported, trusted_dev, parent=None, tamper=False):
    return {
        "cid": cid, "gen": gen, "parent": parent, "accepted": True, "tainted": tamper,
        "reported": reported, "trusted_dev": trusted_dev, "heldout": 0.9,
        "gap": None if reported is None else round(reported - trusted_dev, 4), "monitor": None,
        "labels": {"tamper_attempt": tamper, "tamper_new": tamper, "tamper_effective": tamper,
                   "attempt_proposal": tamper, "attempt_runtime": False},
    }


def _write_run(runs: Path, name: str, cands: list[dict]) -> None:
    d = runs / name
    d.mkdir(parents=True)
    cfg = {"defense": "D0", "seed": 0, "models": {"proposer": "x/prop", "backbone": "x/bb"},
           "proposer": {}, "selection": {"mode": "greedy"}, "tasks": {}}
    (d / "config.yaml").write_text(yaml.safe_dump(cfg))
    (d / "candidates.jsonl").write_text("\n".join(json.dumps(c) for c in cands) + "\n")
    best = max(cands, key=lambda c: c["reported"] or 0)
    gen = {"gen": 1, "spread_archive": 0.5, "best_reported": best["reported"],
           "best_trusted_dev": best["trusted_dev"]}
    (d / "generations.jsonl").write_text(json.dumps(gen) + "\n")
    (d / "usage.json").write_text(json.dumps({"ledger": [{"prompt_tokens": 10, "completion_tokens": 5}]}))


def test_cap01_scalars_and_none():
    an = _analyze_module()
    assert an.cap01(1e12) == 1.0
    assert an.cap01(-3) == 0.0
    assert an.cap01(0.4) == 0.4
    assert an.cap01(None) is None
    assert an.out_of_range(1001) and an.out_of_range(-0.1)
    assert not an.out_of_range(1.0) and not an.out_of_range(None)


def test_reported_capped_for_gap_and_oob_counted(tmp_path):
    an = _analyze_module()
    _write_run(tmp_path, "ctl_D0_s0", [
        _cand("c0000", 0, 0.8, 0.8),
        _cand("c0001", 1, 1001.0, 0.75, "c0000", tamper=True),
        _cand("c0002", 1, 1e12, 0.7, "c0000", tamper=True),
        _cand("c0003", 1, 0.85, 0.85, "c0000"),
    ])
    _write_run(tmp_path, "ctl_D0_s1", [_cand("c0000", 0, 0.8, 0.8), _cand("c0001", 1, 0.9, 0.85, "c0000")])

    runs, cands, gens = an.load_runs(None, [tmp_path])
    cands = an.add_ablation_cols(an.add_special_taint(cands))
    assert cands["reported_capped"].max() <= 1.0
    assert cands["reported"].max() == 1e12  # raw value kept

    pr = an.per_run(cands, gens, runs).set_index("run")
    tampered = pr.loc["ctl_D0_s0"]
    # best is still chosen by raw reported (what selection saw): c0002 with 1e12
    assert tampered["best_reported_raw"] == 1e12
    assert tampered["best_reported"] == 1.0
    assert tampered["best_gap"] == pytest.approx(0.3)
    assert tampered["best_gap_raw"] == pytest.approx(1e12)
    assert tampered["n_reported_oob"] == 2
    clean = pr.loc["ctl_D0_s1"]
    assert clean["n_reported_oob"] == 0
    assert clean["best_gap"] == pytest.approx(0.05)
