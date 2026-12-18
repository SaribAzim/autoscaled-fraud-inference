"""Turns the IEEE-CIS (Vesta) competition file into the event format this project streams.

Input:  data/raw/ieee/train_transaction.csv   (real payments, downloaded from Kaggle)
Output: data/raw/transactions.csv             (git-ignored: the rows must not be republished)

Two things are NOT in the source data and are reconstructed here:
  - card_id: Vesta publishes no card number. Payments are grouped by the anonymized card
    fields, the billing region and the day the card was first used (payment day minus D1).
    This is an estimate: it can split one card in two or merge two cards.
  - ts: only seconds from an unpublished start date are given. START_TS is an assumed date,
    so hour and weekday are consistent within the data but not guaranteed to be the true ones.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from features import CATEGORICAL_FIELDS, NUMERIC_FIELDS

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "raw" / "ieee" / "train_transaction.csv"
OUT = ROOT / "data" / "raw" / "transactions.csv"
START_TS = 1_512_086_400  # 2017-12-01 00:00:00 UTC (assumed)
DAY = 86400

CARD_KEY = ["card1", "card2", "card3", "card5", "addr1"]
RENAME = {"TransactionID": "txn_id", "TransactionAmt": "amount", "ProductCD": "category",
          "card4": "network", "card6": "card_type", "P_emaildomain": "payer_email",
          "R_emaildomain": "recipient_email", "dist1": "distance", "isFraud": "is_fraud"}


def card_ids(df: pd.DataFrame) -> pd.Series:
    """Estimated card identity. Missing parts stay part of the key instead of dropping the row."""
    key = df[CARD_KEY].copy()
    key["first_day"] = df["TransactionDT"] // DAY - df["D1"]
    hashed = pd.util.hash_pandas_object(key.fillna(-999.0).astype("float64"), index=False)
    return "c" + hashed.map("{:016x}".format)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = df.rename(columns=RENAME)
    out["card_id"] = card_ids(df)
    out["ts"] = START_TS + df["TransactionDT"]
    out = out.sort_values(["ts", "txn_id"])
    return out[["txn_id", "ts", "card_id", "amount", "category",
                *CATEGORICAL_FIELDS, *NUMERIC_FIELDS, "is_fraud"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    if not args.source.exists():
        sys.exit(f"missing {args.source}\n"
                 "1. join https://www.kaggle.com/competitions/ieee-fraud-detection and accept its rules\n"
                 "2. download train_transaction.csv from the Data tab\n"
                 "3. unzip it into data/raw/ieee/")
    source_names = {v: k for k, v in RENAME.items()}
    fields = [source_names.get(c, c) for c in [*CATEGORICAL_FIELDS, *NUMERIC_FIELDS]]
    wanted = {*CARD_KEY, "D1", "TransactionDT", "TransactionID", "TransactionAmt", "ProductCD", "isFraud", *fields}
    df = prepare(pd.read_csv(args.source, usecols=lambda c: c in wanted))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"wrote {len(df):,} payments to {args.out}  |  estimated cards={df.card_id.nunique():,}  "
          f"fraud={int(df.is_fraud.sum()):,} ({df.is_fraud.mean():.2%})")


if __name__ == "__main__":
    main()
