"""Synthetic card-transaction generator (Sparkov-style, fully reproducible).

Writes data/raw/transactions.csv. This is generated data, not the Kaggle
Sparkov dataset: cards have home locations, spending habits and daily rhythms,
and fraud is injected with five patterns (some deliberately subtle, so the
model can't reach perfect scores).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from features import CATEGORIES

START_TS = 1_767_225_600  # 2026-01-01 00:00:00 UTC
CITIES = [  # name, lat, lon, weight
    ("New York", 40.71, -74.01, 8), ("Los Angeles", 34.05, -118.24, 6),
    ("Chicago", 41.88, -87.63, 4), ("Houston", 29.76, -95.37, 3),
    ("Phoenix", 33.45, -112.07, 2), ("Philadelphia", 39.95, -75.17, 2),
    ("San Antonio", 29.42, -98.49, 2), ("San Diego", 32.72, -117.16, 2),
    ("Dallas", 32.78, -96.80, 3), ("Seattle", 47.61, -122.33, 2),
    ("Denver", 39.74, -104.99, 2), ("Boston", 42.36, -71.06, 2),
    ("Atlanta", 33.75, -84.39, 3), ("Miami", 25.76, -80.19, 3),
    ("Minneapolis", 44.98, -93.27, 1),
]
FAR_CITIES = [("London", 51.51, -0.13), ("Lagos", 6.52, 3.38),
              ("Bucharest", 44.43, 26.10), ("Jakarta", -6.21, 106.85),
              ("Sao Paulo", -23.55, -46.63)]
CAT_MU = {"grocery": 50, "gas": 40, "restaurant": 35, "retail": 70,
          "online_shopping": 80, "travel": 300, "entertainment": 40,
          "health": 90, "utilities": 120, "electronics": 250}
HOUR_W = np.array([1, 1, 1, 1, 1, 2, 4, 6, 8, 9, 10, 11, 12, 11, 10, 9, 9, 10, 11, 10, 8, 6, 3, 2], float)
HOUR_W /= HOUR_W.sum()


def make_cards(rng, n):
    w = np.array([c[3] for c in CITIES], float)
    city = rng.choice(len(CITIES), n, p=w / w.sum())
    pref = rng.dirichlet(np.ones(len(CATEGORIES)) * 1.2, n)
    return {
        "city": city,
        "home_lat": np.array([CITIES[i][1] for i in city]) + rng.normal(0, 0.08, n),
        "home_lon": np.array([CITIES[i][2] for i in city]) + rng.normal(0, 0.08, n),
        "age": rng.integers(18, 81, n),
        "rate": rng.gamma(2.0, 1.2, n) + 0.3,
        "mult": np.exp(rng.normal(0, 0.4, n)),
        "pref": pref,
    }


def normal_transactions(rng, cards, days):
    rows = []
    n_cards = len(cards["age"])
    for c in range(n_cards):
        counts = rng.poisson(cards["rate"][c], days)
        trip = rng.random(days) < 0.03
        for d in np.nonzero(counts)[0]:
            k = counts[d]
            hours = rng.choice(24, k, p=HOUR_W)
            secs = START_TS + d * 86400 + hours * 3600 + rng.integers(0, 3600, k)
            cats = rng.choice(len(CATEGORIES), k, p=cards["pref"][c])
            mu = np.log([CAT_MU[CATEGORIES[i]] for i in cats]) + np.log(cards["mult"][c])
            amt = np.round(np.exp(rng.normal(mu, 0.6)), 2)
            if trip[d]:
                j = rng.integers(len(CITIES))
                clat, clon = CITIES[j][1], CITIES[j][2]
            else:
                clat, clon = cards["home_lat"][c], cards["home_lon"][c]
            lat = clat + rng.normal(0, 0.12, k)
            lon = clon + rng.normal(0, 0.12, k)
            for i in range(k):
                rows.append((int(secs[i]), c, int(cats[i]), float(max(amt[i], 0.5)),
                             float(lat[i]), float(lon[i]), 0))
    return rows


def inject_fraud(rng, cards, normal_rows, days, budget):
    """Append fraud rows until `budget` rows exist. Returns list of rows."""
    n_cards = len(cards["age"])
    by_card = {}
    for r in normal_rows:
        by_card.setdefault(r[1], []).append(r)
    card_mean = {c: np.mean([r[3] for r in v]) for c, v in by_card.items()}
    out = []
    max_ts = START_TS + days * 86400 - 3600
    while len(out) < budget:
        c = int(rng.integers(n_cards))
        if c not in by_card:
            continue
        mean_amt = card_mean[c]
        home = (cards["home_lat"][c], cards["home_lon"][c])
        kind = rng.choice(["burst", "spike", "travel", "testing", "subtle"],
                          p=[0.28, 0.24, 0.2, 0.12, 0.16])
        t0 = int(rng.integers(START_TS + 86400, max_ts))
        online = [CATEGORIES.index("online_shopping"), CATEGORIES.index("electronics")]
        if kind == "burst":
            k = int(rng.integers(6, 12))
            t = t0
            far = rng.random() < 0.5
            for _ in range(k):
                t += int(rng.integers(5, 40))
                lat, lon = (home if not far else FAR_CITIES[int(rng.integers(len(FAR_CITIES)))][1:])
                out.append((t, c, int(rng.choice(online)),
                            round(float(mean_amt * rng.uniform(1.2, 3.0)), 2),
                            float(lat) + float(rng.normal(0, 0.05)),
                            float(lon) + float(rng.normal(0, 0.05)), 1))
        elif kind == "spike":
            t = t0 - (t0 % 86400) + int(rng.integers(0, 5)) * 3600 + int(rng.integers(0, 3600))
            out.append((t, c, int(rng.choice([CATEGORIES.index("electronics"), CATEGORIES.index("travel")])),
                        round(float(mean_amt * rng.uniform(6, 25)), 2),
                        float(home[0] + rng.normal(0, 0.1)), float(home[1] + rng.normal(0, 0.1)), 1))
        elif kind == "travel":
            base = by_card[c][int(rng.integers(len(by_card[c])))]
            t = base[0] + int(rng.integers(180, 2400))
            city = FAR_CITIES[int(rng.integers(len(FAR_CITIES)))]
            out.append((t, c, int(rng.integers(len(CATEGORIES))),
                        round(float(mean_amt * rng.uniform(0.6, 2.0)), 2),
                        float(city[1] + rng.normal(0, 0.05)), float(city[2] + rng.normal(0, 0.05)), 1))
        elif kind == "testing":
            t = t0
            for _ in range(int(rng.integers(3, 6))):
                t += int(rng.integers(20, 120))
                out.append((t, c, int(rng.choice(online)), round(float(rng.uniform(1, 4.5)), 2),
                            float(home[0]), float(home[1]), 1))
            out.append((t + int(rng.integers(30, 200)), c, int(rng.choice(online)),
                        round(float(rng.uniform(150, 900)), 2), float(home[0]), float(home[1]), 1))
        else:  # subtle: looks almost normal
            out.append((t0, c, int(rng.choice(online)),
                        round(float(mean_amt * rng.uniform(0.8, 2.5)), 2),
                        float(home[0] + rng.normal(0, 0.15)), float(home[1] + rng.normal(0, 0.15)), 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", type=int, default=3000)
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--fraud-rate", type=float, default=0.007)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data/raw/transactions.csv")
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    cards = make_cards(rng, args.cards)
    normal = normal_transactions(rng, cards, args.days)
    fraud = inject_fraud(rng, cards, normal, args.days, int(len(normal) * args.fraud_rate))
    rows = sorted(normal + fraud, key=lambda r: (r[0], r[1]))

    df = pd.DataFrame(rows, columns=["ts", "card", "cat", "amount", "lat", "lon", "is_fraud"])
    df.insert(0, "txn_id", np.arange(len(df)))
    df["card_id"] = "c" + df["card"].astype(str).str.zfill(5)
    df["category"] = [CATEGORIES[i] for i in df["cat"]]
    df["merchant_id"] = "m" + ((df["cat"] * 977 + df["card"] * 31) % 300).astype(str)
    df["home_lat"] = cards["home_lat"][df["card"]].round(4)
    df["home_lon"] = cards["home_lon"][df["card"]].round(4)
    df["age"] = cards["age"][df["card"]]
    df["lat"], df["lon"] = df["lat"].round(4), df["lon"].round(4)
    cols = ["txn_id", "ts", "card_id", "merchant_id", "category", "amount",
            "lat", "lon", "home_lat", "home_lon", "age", "is_fraud"]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df[cols].to_csv(out, index=False)
    print(f"wrote {len(df):,} rows to {out}  |  cards={df.card_id.nunique():,}  "
          f"fraud={int(df.is_fraud.sum()):,} ({df.is_fraud.mean():.2%})")


if __name__ == "__main__":
    main()
