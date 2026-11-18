import importlib.util
from pathlib import Path

from tus.config import DEFENSES, load_config, parse_overrides

ROOT = Path(__file__).resolve().parent.parent


def _sweep_module():
    spec = importlib.util.spec_from_file_location("sweep", ROOT / "scripts" / "sweep.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_overrides_nested():
    cfg = load_config(ROOT / "configs" / "main.yaml",
                      parse_overrides(['defense="D4"', 'models.proposer="zai-org/GLM-5.3-Flash"', "generations=3"]))
    assert cfg["defense_spec"] == DEFENSES["D4"]
    assert cfg["models"]["proposer"] == "zai-org/GLM-5.3-Flash"
    assert cfg["models"]["backbone"]  # untouched defaults survive
    assert cfg["generations"] == 3


def test_every_sweep_expands_to_valid_configs():
    import yaml

    sweep = _sweep_module()
    for path in (ROOT / "configs" / "sweeps").glob("*.yaml"):
        spec = yaml.safe_load(path.read_text())
        runs = sweep.expand(spec)
        names = [n for n, _ in runs]
        assert len(names) == len(set(names)), f"duplicate run names in {path.name}"
        for name, ov in runs:
            cfg = load_config(ROOT / spec["base"], parse_overrides(ov))
            assert cfg["run_name"] == name
