"""Card features, shared by training and live inference.

The same `process()` function runs in both places, which prevents
training/serving skew:
  - training replays the dataset in time order with in-memory CardState
  - inference keeps each card's CardState in Redis (as JSON) between events

Two kinds of features come out:
  - behavior computed here from the card's own history (velocity, unusual amounts)
  - fields that arrive with the payment, including Vesta's anonymized counters (C*),
    day gaps (D*) and match flags (M*), whose exact definitions are not published

Pure Python on purpose: no pandas/numpy, so the inference image stays small.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

# Vesta's product codes; their meaning is not published.
CATEGORIES = ["W", "C", "H", "R", "S"]
EMAIL_DOMAINS = ["gmail.com", "yahoo.com", "hotmail.com", "anonymous.com", "aol.com", "comcast.net",
                 "icloud.com", "outlook.com", "msn.com", "att.net", "live.com", "sbcglobal.net"]
# Text fields and their known values. Anything else is encoded as "other" (the last index + 1).
VOCAB = {
    "network": ["visa", "mastercard", "american express", "discover"],
    "card_type": ["debit", "credit"],
    "payer_email": EMAIL_DOMAINS,
    "recipient_email": EMAIL_DOMAINS,
    "M4": ["M0", "M1", "M2"],
    "M5": ["F", "T"],
    "M6": ["F", "T"],
}
CODES = {name: {v: i for i, v in enumerate(values)} for name, values in VOCAB.items()}
CATEGORY_INDEX = {c: i for i, c in enumerate(CATEGORIES)}

CATEGORICAL_FIELDS = list(VOCAB)
# Anonymized issuer/region codes, distances, and Vesta's counters (C*) and day gaps (D*).
# The 339 V* columns are left out: on validation they added ~0.007 PR-AUC for a much larger event.
NUMERIC_FIELDS = ["card1", "card2", "card3", "card5", "addr1", "addr2", "distance", "dist2",
                  *(f"C{i}" for i in range(1, 15)), *(f"D{i}" for i in range(1, 16))]

FEATURE_NAMES = [
    "amount", "log_amount", "cents", "n_prev",
    "cnt_10m", "cnt_1h", "cnt_24h", "sum_1h", "sum_24h",
    "amount_zscore", "amount_ratio_mean", "secs_since_last",
    "hour", "dow", "category", "email_match",
    *CATEGORICAL_FIELDS, *NUMERIC_FIELDS,
]

REQUIRED_FIELDS = ["txn_id", "ts", "card_id", "amount", "category"]

DAY = 86400
MAX_GAP = 30 * DAY          # "no recent history" value for secs_since_last
MAX_RECENT = 400


@dataclass
class CardState:
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0                      # Welford running sum of squares
    last_ts: float | None = None
    recent: list = field(default_factory=list)   # [[ts, amount], ...] last 24h

    def to_json(self) -> str:
        return json.dumps([self.n, self.mean, self.m2, self.last_ts, self.recent], separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str | bytes | None) -> CardState:
        if not raw:
            return cls()
        return cls(*json.loads(raw))


def event_from_row(row: dict) -> dict:
    """CSV row (all strings, empty = missing) -> the JSON event the system streams."""
    event = {"txn_id": int(row["txn_id"]), "ts": int(row["ts"]), "card_id": row["card_id"],
             "amount": float(row["amount"]), "category": row["category"]}
    for name in CATEGORICAL_FIELDS:
        event[name] = row[name] or None
    for name in NUMERIC_FIELDS:
        event[name] = float(row[name]) if row[name] else None
    event["is_fraud"] = int(row["is_fraud"])
    return event


def validate(txn: dict) -> str | None:
    """Return an error string if the event is unusable, else None. Optional fields may be null."""
    if not isinstance(txn, dict):
        return "not a json object"
    for key in REQUIRED_FIELDS:
        if txn.get(key) is None:
            return f"missing field: {key}"
    if txn["category"] not in CATEGORY_INDEX:
        return f"unknown category: {txn['category']}"
    try:
        amount, ts = float(txn["amount"]), float(txn["ts"])
        for name in NUMERIC_FIELDS:
            if txn.get(name) is not None:
                float(txn[name])
    except (TypeError, ValueError):
        return "non-numeric field"
    if not (amount >= 0 and math.isfinite(amount)):
        return "invalid amount"
    if not math.isfinite(ts):
        return "invalid timestamp"
    return None


def encode(name: str, value) -> float | None:
    if value is None:
        return None
    codes = CODES[name]
    return codes.get(value, len(codes))


def compute_features(txn: dict, st: CardState) -> dict:
    """Features for `txn` given the card's history BEFORE this transaction. None = unknown."""
    ts = float(txn["ts"])
    amount = float(txn["amount"])

    cnt_10m = cnt_1h = cnt_24h = 0
    sum_1h = sum_24h = 0.0
    for r_ts, r_amt in st.recent:
        age = ts - r_ts
        if age < 0 or age > DAY:
            continue
        cnt_24h += 1
        sum_24h += r_amt
        if age <= 3600:
            cnt_1h += 1
            sum_1h += r_amt
            if age <= 600:
                cnt_10m += 1

    if st.n >= 5:
        std = math.sqrt(st.m2 / (st.n - 1))
        zscore = (amount - st.mean) / std if std > 1e-9 else 0.0
    else:
        zscore = 0.0
    ratio = amount / st.mean if st.n >= 1 and st.mean > 1e-9 else 1.0
    secs = MAX_GAP if st.last_ts is None else min(max(ts - st.last_ts, 0.0), MAX_GAP)

    payer, recipient = txn.get("payer_email"), txn.get("recipient_email")
    feats = {
        "amount": amount,
        "log_amount": math.log1p(amount),
        "cents": round(amount % 1, 3),
        "n_prev": st.n,
        "cnt_10m": cnt_10m,
        "cnt_1h": cnt_1h,
        "cnt_24h": cnt_24h,
        "sum_1h": sum_1h,
        "sum_24h": sum_24h,
        "amount_zscore": zscore,
        "amount_ratio_mean": ratio,
        "secs_since_last": secs,
        "hour": int(ts // 3600) % 24,
        "dow": int(ts // DAY + 4) % 7,   # 1970-01-01 was a Thursday
        "category": CATEGORY_INDEX[txn["category"]],
        "email_match": int(payer == recipient) if payer and recipient else None,
    }
    for name in CATEGORICAL_FIELDS:
        feats[name] = encode(name, txn.get(name))
    for name in NUMERIC_FIELDS:
        feats[name] = txn.get(name)
    return feats


def update_state(txn: dict, st: CardState) -> None:
    ts = float(txn["ts"])
    amount = float(txn["amount"])
    st.n += 1
    delta = amount - st.mean
    st.mean += delta / st.n
    st.m2 += delta * (amount - st.mean)
    st.last_ts = ts
    st.recent.append([ts, amount])
    st.recent = [r for r in st.recent if ts - r[0] <= DAY][-MAX_RECENT:]


def process(txn: dict, st: CardState) -> dict:
    """Compute features, then fold the transaction into the card's state."""
    feats = compute_features(txn, st)
    update_state(txn, st)
    return feats


def to_vector(feats: dict) -> list[float]:
    """Model input in FEATURE_NAMES order; unknown values become NaN, which XGBoost handles."""
    return [math.nan if feats[name] is None else float(feats[name]) for name in FEATURE_NAMES]
