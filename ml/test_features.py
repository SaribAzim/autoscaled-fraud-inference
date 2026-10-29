import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from features import (CardState, FEATURE_NAMES, compute_features, process,  # noqa: E402
                      to_vector, validate)


def txn(ts, amount=20.0, lat=40.71, lon=-74.01, cat="grocery", card="c1"):
    return {"ts": ts, "card_id": card, "amount": amount, "lat": lat, "lon": lon,
            "home_lat": 40.71, "home_lon": -74.01, "age": 40, "category": cat}


def test_first_transaction_has_no_history():
    f = compute_features(txn(1000), CardState())
    assert f["n_prev"] == 0 and f["cnt_1h"] == 0 and f["speed_kmh"] == 0.0


def test_velocity_counts():
    st = CardState()
    for i in range(6):
        process(txn(1000 + i * 30), st)
    f = compute_features(txn(1000 + 6 * 30), st)
    assert f["cnt_10m"] == 6 and f["cnt_1h"] == 6


def test_amount_spike_zscore():
    st = CardState()
    for i in range(10):
        process(txn(1000 + i * 3600, amount=20 + (i % 3)), st)
    f = compute_features(txn(1000 + 11 * 3600, amount=500), st)
    assert f["amount_zscore"] > 10 and f["amount_ratio_mean"] > 10


def test_impossible_travel_speed():
    st = CardState()
    process(txn(1000), st)
    f = compute_features(txn(1600, lat=51.51, lon=-0.13), st)  # NYC -> London in 10 min
    assert f["dist_last_km"] > 5000 and f["speed_kmh"] > 900


def test_state_roundtrip_matches_in_memory():
    """Serving keeps state in Redis as JSON; features must equal the in-memory (training) path."""
    events = [txn(1000 + i * 700, amount=10 + (i * 7) % 90, lat=40.7 + (i % 5) * 0.01) for i in range(40)]
    mem, st = [], CardState()
    for e in events:
        mem.append(to_vector(process(e, st)))
    via_json, raw = [], None
    for e in events:
        st2 = CardState.from_json(raw)
        via_json.append(to_vector(process(e, st2)))
        raw = st2.to_json()
    assert mem == via_json
    assert len(mem[0]) == len(FEATURE_NAMES)


def test_validate():
    assert validate(txn(1)) is None
    bad = txn(1)
    del bad["amount"]
    assert validate(bad) == "missing field: amount"
    assert validate(txn(1, cat="nope")).startswith("unknown category")
    assert validate(txn(1, lat=999)) == "invalid coordinates"
    assert validate(txn(1, amount=-5)) == "invalid amount"
