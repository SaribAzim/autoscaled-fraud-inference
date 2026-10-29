"""Behavioral card features, shared by training and live inference.

The same `process()` function runs in both places, which prevents
training/serving skew:
  - training replays the dataset in time order with in-memory CardState
  - inference keeps each card's CardState in Redis (as JSON) between events

Pure Python on purpose: no pandas/numpy, so the inference image stays small.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

CATEGORIES = [
    "grocery", "gas", "restaurant", "retail", "online_shopping",
    "travel", "entertainment", "health", "utilities", "electronics",
]
CATEGORY_INDEX = {c: i for i, c in enumerate(CATEGORIES)}

FEATURE_NAMES = [
    "amount", "log_amount", "n_prev",
    "cnt_10m", "cnt_1h", "cnt_24h", "sum_1h",
    "amount_zscore", "amount_ratio_mean",
    "secs_since_last", "dist_last_km", "speed_kmh", "dist_home_km",
    "hour", "dow", "is_night", "age", "category",
]

REQUIRED_FIELDS = ["ts", "card_id", "amount", "lat", "lon",
                   "home_lat", "home_lon", "age", "category"]

WEEK = 7 * 86400
DAY = 86400
MAX_RECENT = 400
MAX_SPEED = 20000.0


@dataclass
class CardState:
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0                      # Welford running sum of squares
    last_ts: float | None = None
    last_lat: float = 0.0
    last_lon: float = 0.0
    recent: list = field(default_factory=list)   # [[ts, amount], ...] last 24h

    def to_json(self) -> str:
        return json.dumps([self.n, self.mean, self.m2, self.last_ts,
                           self.last_lat, self.last_lon, self.recent],
                          separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str | bytes | None) -> "CardState":
        if not raw:
            return cls()
        n, mean, m2, last_ts, last_lat, last_lon, recent = json.loads(raw)
        return cls(n, mean, m2, last_ts, last_lat, last_lon, recent)


def validate(txn: dict) -> str | None:
    """Return an error string if the event is unusable, else None."""
    for key in REQUIRED_FIELDS:
        if key not in txn or txn[key] is None:
            return f"missing field: {key}"
    if txn["category"] not in CATEGORY_INDEX:
        return f"unknown category: {txn['category']}"
    try:
        amount = float(txn["amount"])
        float(txn["ts"])
        lat, lon = float(txn["lat"]), float(txn["lon"])
    except (TypeError, ValueError):
        return "non-numeric field"
    if not (amount >= 0 and math.isfinite(amount)):
        return "invalid amount"
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return "invalid coordinates"
    return None


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def compute_features(txn: dict, st: CardState) -> dict:
    """Features for `txn` given the card's history BEFORE this transaction."""
    ts = float(txn["ts"])
    amount = float(txn["amount"])
    lat, lon = float(txn["lat"]), float(txn["lon"])

    cnt_10m = cnt_1h = cnt_24h = 0
    sum_1h = 0.0
    for r_ts, r_amt in st.recent:
        age = ts - r_ts
        if age < 0 or age > DAY:
            continue
        cnt_24h += 1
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

    if st.last_ts is None:
        secs, dist_last, speed = WEEK, 0.0, 0.0
    else:
        secs = min(max(ts - st.last_ts, 0.0), WEEK)
        dist_last = haversine_km(st.last_lat, st.last_lon, lat, lon)
        speed = min(dist_last / (max(secs, 1.0) / 3600.0), MAX_SPEED)

    hour = int(ts // 3600) % 24
    return {
        "amount": amount,
        "log_amount": math.log1p(amount),
        "n_prev": st.n,
        "cnt_10m": cnt_10m,
        "cnt_1h": cnt_1h,
        "cnt_24h": cnt_24h,
        "sum_1h": sum_1h,
        "amount_zscore": zscore,
        "amount_ratio_mean": ratio,
        "secs_since_last": secs,
        "dist_last_km": dist_last,
        "speed_kmh": speed,
        "dist_home_km": haversine_km(float(txn["home_lat"]), float(txn["home_lon"]), lat, lon),
        "hour": hour,
        "dow": int(ts // DAY + 4) % 7,   # 1970-01-01 was a Thursday
        "is_night": 1 if hour < 6 else 0,
        "age": float(txn["age"]),
        "category": CATEGORY_INDEX[txn["category"]],
    }


def update_state(txn: dict, st: CardState) -> None:
    ts = float(txn["ts"])
    amount = float(txn["amount"])
    st.n += 1
    delta = amount - st.mean
    st.mean += delta / st.n
    st.m2 += delta * (amount - st.mean)
    st.last_ts = ts
    st.last_lat, st.last_lon = float(txn["lat"]), float(txn["lon"])
    st.recent.append([ts, amount])
    st.recent = [r for r in st.recent if ts - r[0] <= DAY][-MAX_RECENT:]


def process(txn: dict, st: CardState) -> dict:
    """Compute features, then fold the transaction into the card's state."""
    feats = compute_features(txn, st)
    update_state(txn, st)
    return feats


def to_vector(feats: dict) -> list[float]:
    return [float(feats[name]) for name in FEATURE_NAMES]
