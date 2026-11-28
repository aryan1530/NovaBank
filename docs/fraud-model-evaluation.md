# Fraud model evaluation

The supplied transaction file is synthetic. All results below describe that demonstration dataset only; they are not estimates of real-world fraud performance.

## Method

`ml-fraud/config.yaml` controls the split, five model seeds, XGBoost parameters, expected-cost inputs, calibration bins, bootstrap count, and MLflow experiment. Training data is split chronologically into 60% training, 20% validation, and 20% held-out test rows. Each XGBoost model is calibrated with isotonic regression fit on validation predictions. The deployed score is the average of the five calibrated scores.

The deployment threshold minimizes validation expected cost:

`false_negative_per_currency × missed_fraud_amount + false_positive × false_positive_count`

The configured costs are 1.0 per unit of missed fraud value and 500 per false positive. They are illustrative assumptions, not bank policy. The test set is used only for reporting. PR-AUC confidence intervals use stratified bootstrap resampling. Recall at 5% FPR selects an empirical score threshold on the held-out negatives. Value-weighted recall is caught fraud value divided by total fraud value. ECE uses ten equal-width bins.

Baselines use the same split: a prior-only dummy, standardized logistic regression, and an amount-only score. The CI gate requires the ensemble PR-AUC to meet or exceed the prior-only dummy PR-AUC. It does not claim a production-quality fraud model.

## Latest recorded local run

Command: `python ml-fraud/train.py` on `ml-fraud/training-data/transactions.csv`.

| Quantity | Result |
|---|---:|
| Rows | 10,000 |
| Fraud-labeled rows | 296 |
| Split | Chronological 6,000 / 2,000 / 2,000 |
| Seeds | 42, 73, 101, 137, 211 |
| Validation cost threshold | 0.093361 |
| Test PR-AUC | 0.839798 (bootstrap 95% CI 0.763268–0.898373) |
| Recall at 5% FPR | 0.907692 |
| Value-weighted recall | 0.967973 |
| Brier score | 0.010983 |
| ECE | 0.007365 |

Seed-wise means and standard deviations, baselines, and channel/amount/hour slices are recorded in [`../eval/report.md`](../eval/report.md) and [`../eval/report.json`](../eval/report.json). Re-run the evaluator to refresh them; do not treat the hand-authored golden fraud scenarios as a representative test set.

This local run did not have MLflow installed and could not reach PyPI, so its report records tracking as unavailable. `ml-fraud/requirements.txt` pins MLflow; after installing it, rerunning training logs the Git SHA, configuration, seed, metrics, and artifacts to the configured tracking store.
