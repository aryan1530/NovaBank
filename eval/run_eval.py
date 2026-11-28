"""Train, calibrate, evaluate and report the NovaBank fraud model."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import IsotonicRegression
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, precision_recall_curve,
                             recall_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "ml-fraud" / "models"
sys.path.insert(0, str(ROOT / "ml-fraud"))
import train as training  # noqa: E402


def expected_cost(y, scores, amounts, fn_cost, fp_cost):
    candidates = np.unique(np.r_[0.0, scores, 1.0])
    best = (float("inf"), 0.5)
    y = np.asarray(y, dtype=int)
    amounts = np.asarray(amounts, dtype=float)
    for threshold in candidates:
        flagged = scores >= threshold
        cost = (fn_cost * amounts[(y == 1) & ~flagged]).sum() + fp_cost * ((y == 0) & flagged).sum()
        if cost < best[0]:
            best = (float(cost), float(threshold))
    return {"expected_cost": best[0], "threshold": best[1]}


def recall_at_fpr(y, scores, cap=0.05):
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=float)
    negatives = scores[y == 0]
    if not len(negatives) or not np.any(y == 1):
        return 0.0
    candidates = np.sort(np.unique(negatives))
    valid = [threshold for threshold in candidates if np.mean(negatives >= threshold) <= cap]
    threshold = valid[0] if valid else np.nextafter(negatives.max(), np.inf)
    return float(recall_score(y, scores >= threshold, zero_division=0))


def value_weighted_recall(y, scores, amounts, threshold):
    y = np.asarray(y, dtype=int)
    amounts = np.asarray(amounts, dtype=float)
    fraud_value = amounts[y == 1].sum()
    if fraud_value <= 0:
        return 0.0
    return float(amounts[(y == 1) & (scores >= threshold)].sum() / fraud_value)


def expected_calibration_error(y, scores, bins=10):
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    result = 0.0
    for index in range(bins):
        selected = ((scores >= edges[index]) & (scores < edges[index + 1]))
        if index == bins - 1:
            selected |= scores == 1.0
        if selected.any():
            result += selected.mean() * abs(scores[selected].mean() - y[selected].mean())
    return float(result)


def bootstrap_pr_auc_ci(y, scores, samples, seed):
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=float)
    rng = np.random.default_rng(seed)
    positives, negatives = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    if not len(positives) or not len(negatives):
        return [None, None]
    values = []
    for _ in range(samples):
        indices = np.r_[rng.choice(positives, len(positives), replace=True),
                        rng.choice(negatives, len(negatives), replace=True)]
        values.append(average_precision_score(y[indices], scores[indices]))
    return [float(v) for v in np.quantile(values, [0.025, 0.975])]


def metric_set(y, scores, amounts, threshold, ece_bins):
    y = np.asarray(y, dtype=int)
    scores = np.asarray(scores, dtype=float)
    predictions = scores >= threshold
    return {
        "pr_auc": float(average_precision_score(y, scores)),
        "recall_at_5pct_fpr": recall_at_fpr(y, scores),
        "value_weighted_recall": value_weighted_recall(y, scores, amounts, threshold),
        "brier_score": float(brier_score_loss(y, scores)),
        "ece": expected_calibration_error(y, scores, ece_bins),
        "recall_at_cost_threshold": float(recall_score(y, predictions, zero_division=0)),
    }


def slices_report(X, y, amounts, scores, threshold, ece_bins):
    result = {}
    amount = X["amount"].to_numpy()
    hour = X["hour"].to_numpy()
    channel_names = {value: key for key, value in training.CHANNELS.items()}
    groups = {
        "channel": X["channel"].map(channel_names).fillna("UNKNOWN").astype(str).to_numpy(),
        "amount_band": np.select([amount < 10000, amount < 100000], ["low", "medium"], default="high"),
        "hour_band": np.select([hour < 6, hour >= 23], ["overnight", "late"], default="day/evening"),
    }
    for dimension, values in groups.items():
        result[dimension] = {}
        for value in sorted(set(values)):
            mask = values == value
            if mask.sum() < 2:
                continue
            labels = np.asarray(y)[mask]
            subset_scores = scores[mask]
            metrics = {"rows": int(mask.sum()), "fraud_rows": int(labels.sum())}
            if len(np.unique(labels)) == 2:
                metrics.update(metric_set(labels, subset_scores, np.asarray(amounts)[mask], threshold, ece_bins))
            result[dimension][str(value)] = metrics
    return result


def load_mlflow():
    try:
        import mlflow
        return mlflow
    except ImportError:
        return None


def write_markdown(report, path):
    summary = report["summary"]
    lines = ["# Fraud model evaluation", "", "This report is generated from the configured synthetic or supplied dataset. See `data.source`; metrics are not real-world estimates.",
             "", f"- Source: `{report['data']['source']}`", f"- Split: {report['data']['split']}",
             f"- Seeds: {', '.join(map(str, report['seeds']))}", f"- Threshold: `{report['threshold']:.6f}` (selected on validation expected cost)",
             "", "## Test-set metrics (five-seed ensemble)", "", "| Metric | Value | Bootstrap 95% CI |", "|---|---:|---:|"]
    for key, value in summary.items():
        ci = report.get("bootstrap_95_ci", {}).get(key)
        ci_text = f"{ci[0]:.6f}–{ci[1]:.6f}" if ci and ci[0] is not None else "—"
        lines.append(f"| {key} | {value:.6f} | {ci_text} |")
    lines += ["", "## Baselines", "", "| Model | PR-AUC | Recall at 5% FPR | Value-weighted recall |", "|---|---:|---:|---:|"]
    for name, metrics in report["baselines"].items():
        lines.append(f"| {name} | {metrics['pr_auc']:.6f} | {metrics['recall_at_5pct_fpr']:.6f} | {metrics['value_weighted_recall']:.6f} |")
    lines += ["", "## Seed variability", "", "| Metric | Mean | Std |", "|---|---:|---:|"]
    for key, values in report["per_seed"].items():
        lines.append(f"| {key} | {values['mean']:.6f} | {values['std']:.6f} |")
    lines += ["", "## Slice results", "", "```json", json.dumps(report["slices"], indent=2), "```", "",
              "Confidence intervals use stratified bootstrap resampling of the held-out test set. Slice and baseline scores are descriptive and inherit the dataset's synthetic nature.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(input_path: Path, config_path: Path, output_dir: Path):
    # config.yaml uses JSON syntax, which is valid YAML, so evaluation has no extra parser dependency.
    config = json.loads(config_path.read_text(encoding="utf-8"))
    X, y, timestamps, data_meta = training.prepare_csv(input_path) if input_path.exists() else (
        training.synthetic_dataset()[training.FEATURES], None, None, {"source": "built-in synthetic fallback"})
    if y is None:
        data = training.synthetic_dataset()
        X, y = data[training.FEATURES], data.y
    if timestamps is not None:
        tx, ty, vx, vy, ex, ey = training.chronological_split(X, y)
        splits = (tx, ty, vx, vy, ex, ey)
        data_meta["split"] = "chronological 60/20/20"
    else:
        from sklearn.model_selection import train_test_split
        x_tv, ex, y_tv, ey = train_test_split(X, y, test_size=0.2, random_state=config["seed"], stratify=y)
        tx, vx, ty, vy = train_test_split(x_tv, y_tv, test_size=0.25, random_state=config["seed"], stratify=y_tv)
        splits = (tx, ty, vx, vy, ex, ey)
        data_meta["split"] = "stratified 60/20/20"
    tx, ty, vx, vy, ex, ey = splits
    amounts = X["amount"].to_numpy(dtype=float)
    test_amounts = ex["amount"].to_numpy(dtype=float)
    model_config = config["model"]
    cost_config = config["cost"]
    seeds = config["seeds"]
    y_val, y_test = np.asarray(vy), np.asarray(ey)
    val_predictions, test_predictions, per_seed_metrics = [], [], {}
    model_dir = MODEL_DIR
    model_dir.mkdir(parents=True, exist_ok=True)
    mlflow = load_mlflow() if config.get("tracking", {}).get("enabled", True) else None
    if mlflow:
        default_tracking_uri = f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}"
        mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", default_tracking_uri))
        mlflow.set_experiment(config["tracking"].get("experiment", "novabank-fraud"))
    git_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True).stdout.strip() or "unknown"
    for seed in seeds:
        params = {**model_config, "random_state": int(seed), "scale_pos_weight": max(1.0, (len(ty) - int(ty.sum())) / max(int(ty.sum()), 1))}
        model = XGBClassifier(**params)
        model.fit(tx, ty, eval_set=[(vx, vy)], verbose=False)
        val_raw = model.predict_proba(vx)[:, 1]
        test_raw = model.predict_proba(ex)[:, 1]
        calibrator = IsotonicRegression(out_of_bounds="clip").fit(val_raw, y_val)
        val_score = calibrator.predict(val_raw)
        test_score = calibrator.predict(test_raw)
        val_predictions.append(val_score)
        test_predictions.append(test_score)
        model.save_model(model_dir / f"fraud_xgb_seed{seed}.json")
        joblib.dump(calibrator, model_dir / f"calibrator_seed{seed}.joblib")
        seed_threshold = expected_cost(y_val, val_score, vx.amount.to_numpy(), **{
            "fn_cost": cost_config["false_negative_per_currency"], "fp_cost": cost_config["false_positive"]})["threshold"]
        per_seed_metrics[str(seed)] = metric_set(y_test, test_score, test_amounts, seed_threshold, config["evaluation"]["ece_bins"])
        if mlflow:
            with mlflow.start_run(run_name=f"seed-{seed}"):
                mlflow.log_params({**params, "seed": seed, "git_sha": git_sha, "config": json.dumps(config, sort_keys=True)})
                mlflow.log_metrics({**per_seed_metrics[str(seed)], "validation_threshold": seed_threshold})
                mlflow.log_artifact(str(config_path))
                mlflow.log_artifact(str(model_dir / f"fraud_xgb_seed{seed}.json"))
                mlflow.log_artifact(str(model_dir / f"calibrator_seed{seed}.joblib"))
    shutil.copyfile(model_dir / f"fraud_xgb_seed{seeds[0]}.json", model_dir / "fraud_xgb.json")
    shutil.copyfile(model_dir / f"calibrator_seed{seeds[0]}.joblib", model_dir / "calibrator.joblib")
    val_ensemble = np.mean(val_predictions, axis=0)
    test_ensemble = np.mean(test_predictions, axis=0)
    threshold_result = expected_cost(y_val, val_ensemble, vx.amount.to_numpy(),
                                     cost_config["false_negative_per_currency"], cost_config["false_positive"])
    chosen_threshold = threshold_result["threshold"]
    summary = metric_set(y_test, test_ensemble, test_amounts, chosen_threshold, config["evaluation"]["ece_bins"])
    names = list(next(iter(per_seed_metrics.values())))
    seed_summary = {name: {"mean": float(np.mean([m[name] for m in per_seed_metrics.values()])),
                           "std": float(np.std([m[name] for m in per_seed_metrics.values()], ddof=1))}
                    for name in names}
    # Baselines are fit only on training data; thresholds come from validation data.
    dummy = DummyClassifier(strategy="prior").fit(tx, ty)
    logistic = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced", random_state=config["seed"])).fit(tx, ty)
    amount_val, amount_test = vx.amount.to_numpy(), ex.amount.to_numpy()
    baseline_scores = {
        "dummy_prior": (dummy.predict_proba(ex)[:, 1], dummy.predict_proba(vx)[:, 1]),
        "logistic_regression": (logistic.predict_proba(ex)[:, 1], logistic.predict_proba(vx)[:, 1]),
        "amount_rule": (np.clip(ex.amount.to_numpy() / max(float(tx.amount.max()), 1), 0, 1),
                        np.clip(vx.amount.to_numpy() / max(float(tx.amount.max()), 1), 0, 1)),
    }
    baselines = {}
    for name, (test_score, val_score) in baseline_scores.items():
        val_threshold = expected_cost(y_val, val_score, amount_val, cost_config["false_negative_per_currency"], cost_config["false_positive"])["threshold"]
        baselines[name] = metric_set(y_test, test_score, test_amounts, val_threshold, config["evaluation"]["ece_bins"])
    primary_metrics = ["pr_auc", "recall_at_5pct_fpr", "value_weighted_recall", "brier_score", "ece"]
    report = {
        "data": {**data_meta, "rows": int(len(y)), "fraud_rows": int(y.sum()), "split_rows": {"train": len(ty), "validation": len(vy), "test": len(ey)}},
        "git_sha": git_sha, "config": config, "seeds": seeds, "threshold": chosen_threshold,
        "validation_expected_cost": threshold_result["expected_cost"], "summary": summary,
        "per_seed": seed_summary, "per_seed_metrics": per_seed_metrics, "baselines": baselines,
        "bootstrap_95_ci": {key: bootstrap_pr_auc_ci(y_test, test_ensemble, config["evaluation"]["bootstrap_samples"], config["seed"])
                             if key == "pr_auc" else None for key in primary_metrics},
        "slices": slices_report(ex, y_test, test_amounts, test_ensemble, chosen_threshold, config["evaluation"]["ece_bins"]),
        "tracking": "mlflow" if mlflow else "unavailable: install ml-fraud/requirements.txt",
    }
    # Serve the calibrated five-model ensemble and its validation-selected threshold.
    (model_dir / "metrics.json").write_text(json.dumps({"threshold": chosen_threshold, **summary, "features": training.FEATURES}, indent=2), encoding="utf-8")
    (output_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_markdown(report, output_dir / "report.md")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=training.DEFAULT_INPUT)
    parser.add_argument("--config", type=Path, default=ROOT / "ml-fraud" / "config.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "eval")
    args = parser.parse_args()
    report = run(args.input, args.config, args.output)
    print(json.dumps({"summary": report["summary"], "threshold": report["threshold"], "baselines": report["baselines"], "tracking": report["tracking"]}, indent=2))


if __name__ == "__main__":
    main()
