"""Train on the supplied labeled transaction CSV, with time-separated evaluation.

Only features available to the live transfer scorer are used. Identifiers,
post-transaction values, outcome fields and fraud labels are excluded from X.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CHANNELS = {"NEFT": 0, "IMPS": 1, "RTGS": 2, "UPI": 3, "INTERNAL": 4}
FEATURES = ["amount", "hour", "frequency_1h", "new_payee", "channel", "international"]
DEFAULT_INPUT = Path(__file__).parent / "training-data" / "transactions.csv"


def synthetic_dataset(rows: int = 20_000) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    amount = rng.lognormal(8.0, 1.15, rows).clip(1, 1_000_000_000)
    hour = rng.integers(0, 24, rows)
    frequency = rng.poisson(1.2, rows)
    new_payee = rng.binomial(1, 0.12, rows)
    channel = rng.integers(0, 5, rows)
    international = rng.binomial(1, 0.04, rows)
    night = (hour <= 5) | (hour >= 23)
    logits = -5.2 + 0.000004 * amount + 0.38 * frequency + 1.25 * new_payee + 1.1 * international + 0.75 * night
    fraud_probability = 1 / (1 + np.exp(-logits))
    y = rng.binomial(1, fraud_probability)
    return pd.DataFrame(dict(amount=amount, hour=hour, frequency_1h=frequency, new_payee=new_payee,
                             channel=channel, international=international, y=y))


def prepare_csv(path: Path) -> tuple[pd.DataFrame, pd.Series, pd.Series, dict]:
    df = pd.read_csv(path, low_memory=False)
    required = {"timestamp", "amount", "payment_rail", "txn_count_1h", "is_new_beneficiary", "is_international", "is_fraud"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"Training CSV is missing required fields: {', '.join(missing)}")
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    for field in ("amount", "txn_count_1h", "is_new_beneficiary", "is_international", "is_fraud"):
        df[field] = pd.to_numeric(df[field], errors="coerce")
    df = df.dropna(subset=["timestamp", "amount", "txn_count_1h", "is_new_beneficiary", "is_international", "is_fraud"])
    df = df[(df.amount > 0) & df.is_fraud.isin([0, 1])].sort_values("timestamp")
    if df.empty or df.is_fraud.nunique() != 2:
        raise ValueError("Training CSV must contain both legitimate and fraud-labeled transactions")
    X = pd.DataFrame({
        "amount": df.amount.clip(upper=1_000_000_000),
        "hour": df["timestamp"].dt.tz_convert("Asia/Kolkata").dt.hour,
        "frequency_1h": df.txn_count_1h.clip(0, 100),
        "new_payee": df.is_new_beneficiary.clip(0, 1),
        "channel": df.payment_rail.fillna("INTERNAL").str.upper().map(CHANNELS).fillna(CHANNELS["INTERNAL"]),
        "international": df.is_international.clip(0, 1),
    }, columns=FEATURES).astype(float)
    y = df.is_fraud.astype(int)
    times = df.timestamp
    return X, y, times, {"source": path.name, "range_start": times.min().isoformat(), "range_end": times.max().isoformat()}


def chronological_split(X, y):
    train_end = int(len(X) * 0.6)
    validation_end = int(len(X) * 0.8)
    train_x, train_y = X.iloc[:train_end], y.iloc[:train_end]
    val_x, val_y = X.iloc[train_end:validation_end], y.iloc[train_end:validation_end]
    test_x, test_y = X.iloc[validation_end:], y.iloc[validation_end:]
    if min(len(train_x), len(val_x), len(test_x)) == 0 or min(
            train_y.nunique(), val_y.nunique(), test_y.nunique()) < 2:
        raise ValueError("Chronological 60/20/20 split requires both labels in train, validation, and test periods")
    return train_x, train_y, val_x, val_y, test_x, test_y


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent.parent / "eval")
    parser.add_argument("--config", type=Path, default=Path(__file__).parent / "config.yaml")
    args = parser.parse_args()
    runner = Path(__file__).parent.parent / "eval" / "run_eval.py"
    subprocess.run([sys.executable, str(runner), "--input", str(args.input), "--config", str(args.config),
                    "--output", str(args.output)], check=True)


if __name__ == "__main__":
    main()
