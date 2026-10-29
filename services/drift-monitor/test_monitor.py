import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from monitor import psi  # noqa: E402

BASE = {"edges": [None, 10.0, 20.0, 30.0, None], "props": [0.25, 0.25, 0.25, 0.25]}


def test_identical_distribution_has_zero_psi():
    values = [5, 15, 25, 35] * 50
    assert psi(values, BASE) < 0.01


def test_shifted_distribution_exceeds_alert_threshold():
    assert psi([35.0] * 200, BASE) > 0.25


def test_real_baseline_file_is_well_formed():
    root = Path(__file__).resolve().parents[2]
    baseline = json.loads((root / "ml/artifacts/baseline.json").read_text())
    for name, b in baseline.items():
        assert abs(sum(b["props"]) - 1) < 1e-6, name
        assert len(b["edges"]) == len(b["props"]) + 1, name
