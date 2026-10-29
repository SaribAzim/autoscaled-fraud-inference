import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "ml"))
sys.path.insert(0, str(Path(__file__).parent))
from app import explain  # noqa: E402

QUIET = {"cnt_10m": 0, "amount_zscore": 0, "amount_ratio_mean": 1, "speed_kmh": 0, "dist_last_km": 0,
         "secs_since_last": 3600, "is_night": 0, "dist_home_km": 3}


def test_quiet_transaction_has_only_the_default_reason():
    assert explain(QUIET) == ["model score only"]


def test_velocity_and_travel_are_named():
    reasons = explain({**QUIET, "cnt_10m": 7, "speed_kmh": 4000, "dist_last_km": 5000})
    assert any(r.startswith("velocity") for r in reasons)
    assert any(r.startswith("impossible travel") for r in reasons)
