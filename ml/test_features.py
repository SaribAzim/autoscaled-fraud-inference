import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from features import (
    CATEGORICAL_FIELDS,
    FEATURE_NAMES,
    NUMERIC_FIELDS,
    CardState,
    compute_features,
    event_from_row,
    process,
    to_vector,
    validate,
)


def txn(ts, amount=20.0, cat="W", card="c1", **extra):
    event = {"txn_id": ts, "ts": ts, "card_id": card, "amount": amount, "category": cat}
    event.update({name: None for name in CATEGORICAL_FIELDS + NUMERIC_FIELDS})
    event.update(extra)
    return event


def test_first_transaction_has_no_history():
    f = compute_features(txn(1000), CardState())
    assert f["n_prev"] == 0 and f["cnt_1h"] == 0 and f["amount_ratio_mean"] == 1.0


def test_velocity_counts():
    st = CardState()
    for i in range(6):
        process(txn(1000 + i * 30), st)
    f = compute_features(txn(1000 + 6 * 30), st)
    assert f["cnt_10m"] == 6 and f["cnt_1h"] == 6 and f["sum_1h"] == 120.0


def test_amount_spike_zscore():
    st = CardState()
    for i in range(10):
        process(txn(1000 + i * 3600, amount=20 + (i % 3)), st)
    f = compute_features(txn(1000 + 11 * 3600, amount=500), st)
    assert f["amount_zscore"] > 10 and f["amount_ratio_mean"] > 10


def test_missing_fields_become_nan_and_unknown_values_get_their_own_code():
    f = compute_features(txn(1000, payer_email="gmail.com", recipient_email=None, network="unionpay"), CardState())
    vec = dict(zip(FEATURE_NAMES, to_vector(f), strict=True))
    assert math.isnan(vec["email_match"]) and math.isnan(vec["D1"])
    assert vec["payer_email"] == 0.0 and vec["network"] == 4.0   # known index / "other"


def test_email_match():
    same = compute_features(txn(1, payer_email="gmail.com", recipient_email="gmail.com"), CardState())
    diff = compute_features(txn(1, payer_email="gmail.com", recipient_email="yahoo.com"), CardState())
    assert same["email_match"] == 1 and diff["email_match"] == 0


def test_csv_row_parsing():
    row = {name: "" for name in CATEGORICAL_FIELDS + NUMERIC_FIELDS}
    row.update(txn_id="7", ts="1512172800", card_id="cabc", amount="68.5", category="W", M4="M2", D1="14.0",
               is_fraud="1")
    e = event_from_row(row)
    assert e["amount"] == 68.5 and e["M4"] == "M2" and e["D1"] == 14.0 and e["D2"] is None and e["is_fraud"] == 1
    assert validate(e) is None


def test_state_roundtrip_matches_in_memory():
    """Serving keeps state in Redis as JSON; features must equal the in-memory (training) path."""
    events = [txn(1000 + i * 700, amount=10 + (i * 7) % 90, D1=float(i % 4) if i % 3 else None,
                  payer_email="gmail.com" if i % 2 else None) for i in range(40)]
    mem, st = [], CardState()
    for e in events:
        mem.append(to_vector(process(e, st)))
    via_json, raw = [], None
    for e in events:
        st2 = CardState.from_json(raw)
        via_json.append(to_vector(process(e, st2)))
        raw = st2.to_json()
    same = [all(a == b or (math.isnan(a) and math.isnan(b)) for a, b in zip(x, y, strict=True))
            for x, y in zip(mem, via_json, strict=True)]
    assert all(same)
    assert len(mem[0]) == len(FEATURE_NAMES)


def test_validate():
    assert validate(txn(1)) is None
    bad = txn(1)
    del bad["amount"]
    assert validate(bad) == "missing field: amount"
    assert validate(txn(1, cat="nope")).startswith("unknown category")
    assert validate(txn(1, amount=-5)) == "invalid amount"
    assert validate(txn(1, C1="lots")) == "non-numeric field"
    assert validate(["not", "a", "dict"]) == "not a json object"
