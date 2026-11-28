from pathlib import Path
import json
from fastapi import FastAPI
from pydantic import BaseModel, Field
import xgboost as xgb
import numpy as np
import joblib
from fastapi.responses import Response
try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
except ImportError:
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
    _metric_values = {}
    _metric_buckets = {}

    class Counter:
        def __init__(self, name, description):
            self.name = name
            _metric_values[name] = 0

        def inc(self):
            _metric_values[self.name] += 1

    class Histogram:
        def __init__(self, name, description, buckets):
            self.name = name
            self.buckets = buckets
            _metric_buckets[name] = buckets
            _metric_values[name] = []

        def observe(self, value):
            _metric_values[self.name].append(value)

    def generate_latest():
        lines = []
        for name, values in _metric_values.items():
            if isinstance(values, list):
                lines.append(f"# TYPE {name} histogram")
                for bucket in _metric_buckets[name]:
                    count = sum(value <= bucket for value in values)
                    lines.append(f'{name}_bucket{{le="{bucket}"}} {count}')
                lines.append(f'{name}_bucket{{le="+Inf"}} {len(values)}')
                lines.extend([f"{name}_count {len(values)}", f"{name}_sum {sum(values)}"])
            else:
                lines.extend([f"# TYPE {name} counter", f"{name} {values}"])
        return ("\n".join(lines) + "\n").encode()

MODEL_PATH = Path(__file__).parent / "models" / "fraud_xgb.json"
METRICS_PATH = Path(__file__).parent / "models" / "metrics.json"
SUMMARY_PATH = Path(__file__).parent / "models" / "demo-overview.json"
CHANNELS = {"NEFT": 0, "IMPS": 1, "RTGS": 2, "UPI": 3, "INTERNAL": 4}
FEATURES = ["amount", "hour", "frequency_1h", "new_payee", "channel", "international"]

app = FastAPI(title="NovaBank Fraud ML", version="1.0.0")
MODEL_PATHS = sorted(MODEL_PATH.parent.glob("fraud_xgb_seed*.json")) or ([MODEL_PATH] if MODEL_PATH.exists() else [])
models = []
calibrators = []
for model_path in MODEL_PATHS:
    loaded_model = xgb.Booster()
    loaded_model.load_model(str(model_path))
    models.append(loaded_model)
    calibration_path = MODEL_PATH.parent / model_path.name.replace("fraud_xgb_seed", "calibrator_seed").replace(".json", ".joblib")
    if not calibration_path.exists() and model_path == MODEL_PATH:
        calibration_path = MODEL_PATH.parent / "calibrator.joblib"
    calibrators.append(joblib.load(calibration_path) if calibration_path.exists() else None)
model = models[0] if models else None
MODEL_METRICS = json.loads(METRICS_PATH.read_text()) if METRICS_PATH.exists() else {}
try:
    threshold_value = float(MODEL_METRICS.get("threshold", 0.5))
    MODEL_THRESHOLD = threshold_value if np.isfinite(threshold_value) and 0 <= threshold_value <= 1 else 0.5
except (TypeError, ValueError):
    MODEL_THRESHOLD = 0.5

FRAUD_SCORE = Histogram("novabank_fraud_score", "Fraud prediction scores", buckets=(.01, .05, .1, .2, .3, .5, .7, .85, .95, .99, 1.0))
PREDICT_LATENCY = Histogram("novabank_fraud_predict_seconds", "Fraud prediction request latency", buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2))
FALLBACK_PREDICTIONS = Counter("novabank_fraud_fallback_total", "Predictions made without a trained model")


class Features(BaseModel):
    amount: float = Field(gt=0, le=1_000_000_000)
    channel: str = "IMPS"
    userId: int | None = None
    debitAccountId: int | None = None
    hour: int = Field(default=12, ge=0, le=23)
    frequency_1h: int = Field(default=1, ge=0, le=100)
    new_payee: int = Field(default=0, ge=0, le=1)
    international: int = Field(default=0, ge=0, le=1)


@app.get("/health")
def health():
    return {"status": "up", "modelLoaded": bool(models)}


@app.get("/prometheus")
def prometheus_metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/metrics")
def metrics():
    if METRICS_PATH.exists():
        return json.loads(METRICS_PATH.read_text())
    return {"error": "train.py has not been run"}


@app.get("/demo/overview")
def demo_overview():
    if SUMMARY_PATH.exists():
        return json.loads(SUMMARY_PATH.read_text())
    return {"available": False, "message": "No synthetic CSV bundle was supplied for this build."}


@app.post("/predict")
def predict(f: Features):
    from time import perf_counter
    started = perf_counter()
    ch = CHANNELS.get(f.channel.upper(), 1)
    x = np.array([[f.amount, f.hour, f.frequency_1h, f.new_payee, ch, f.international]], dtype=float)
    try:
        if model is None:
            FALLBACK_PREDICTIONS.inc()
            score = min(0.99, f.amount / 500000)
            FRAUD_SCORE.observe(score)
            return {"score": round(score, 4), "threshold": MODEL_THRESHOLD,
                    "reasons": ["rule:fallback_amount_heuristic"]}
        matrix = xgb.DMatrix(x, feature_names=FEATURES)
        model_scores = []
        for current_model, calibrator in zip(models, calibrators):
            raw_score = float(current_model.predict(matrix)[0])
            model_scores.append(float(calibrator.predict([raw_score])[0]) if calibrator else raw_score)
        proba = float(np.mean(model_scores))
        FRAUD_SCORE.observe(proba)
        contributions = model.predict(matrix, pred_contribs=True)[0]
        feature_contributions = [
            {"feature": FEATURES[i], "contribution": round(float(contributions[i]), 5)}
            for i in np.argsort(np.abs(contributions[:-1]))[::-1][:3]
        ]
        reasons = [f"model:{FEATURES[i]}" for i in np.argsort(np.abs(contributions[:-1]))[::-1]
                   if contributions[i] > 0][:3]
        if f.amount > 100000:
            reasons.append("rule:high_amount")
        if f.hour <= 5 or f.hour >= 23:
            reasons.append("rule:off_hours")
        if f.frequency_1h >= 5:
            reasons.append("rule:velocity")
        if f.new_payee:
            reasons.append("rule:new_payee")
        if not reasons:
            reasons.append("model:score")
        risk_level = "HIGH" if proba >= 0.85 else "REVIEW" if proba >= MODEL_THRESHOLD else "LOW"
        return {"score": round(proba, 4), "threshold": round(MODEL_THRESHOLD, 4), "riskLevel": risk_level,
                "reasons": reasons, "explain": reasons, "featureContributions": feature_contributions}
    finally:
        PREDICT_LATENCY.observe(perf_counter() - started)
