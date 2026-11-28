# Fraud model evaluation

This report is generated from the configured synthetic or supplied dataset. See `data.source`; metrics are not real-world estimates.

- Source: `transactions.csv`
- Split: chronological 60/20/20
- Seeds: 42, 73, 101, 137, 211
- Threshold: `0.093361` (selected on validation expected cost)

## Test-set metrics (five-seed ensemble)

| Metric | Value | Bootstrap 95% CI |
|---|---:|---:|
| pr_auc | 0.839798 | 0.763268–0.898373 |
| recall_at_5pct_fpr | 0.907692 | — |
| value_weighted_recall | 0.967973 | — |
| brier_score | 0.010983 | — |
| ece | 0.007365 | — |
| recall_at_cost_threshold | 0.876923 | — |

## Baselines

| Model | PR-AUC | Recall at 5% FPR | Value-weighted recall |
|---|---:|---:|---:|
| dummy_prior | 0.032500 | 0.000000 | 1.000000 |
| logistic_regression | 0.629676 | 0.861538 | 0.968631 |
| amount_rule | 0.178573 | 0.276923 | 0.984221 |

## Seed variability

| Metric | Mean | Std |
|---|---:|---:|
| pr_auc | 0.813245 | 0.006137 |
| recall_at_5pct_fpr | 0.886154 | 0.008427 |
| value_weighted_recall | 0.968855 | 0.000964 |
| brier_score | 0.011102 | 0.000115 |
| ece | 0.007509 | 0.000808 |
| recall_at_cost_threshold | 0.886154 | 0.008427 |

## Slice results

```json
{
  "channel": {
    "IMPS": {
      "rows": 210,
      "fraud_rows": 25,
      "pr_auc": 0.764525407655225,
      "recall_at_5pct_fpr": 0.84,
      "value_weighted_recall": 0.9579428418948841,
      "brier_score": 0.0480137913944757,
      "ece": 0.04384275672380768,
      "recall_at_cost_threshold": 0.84
    },
    "INTERNAL": {
      "rows": 573,
      "fraud_rows": 11,
      "pr_auc": 0.9545454545454545,
      "recall_at_5pct_fpr": 1.0,
      "value_weighted_recall": 0.9878544179695863,
      "brier_score": 0.003076349253786784,
      "ece": 0.005138413218722839,
      "recall_at_cost_threshold": 0.9090909090909091
    },
    "NEFT": {
      "rows": 327,
      "fraud_rows": 14,
      "pr_auc": 0.9544172932330827,
      "recall_at_5pct_fpr": 1.0,
      "value_weighted_recall": 1.0,
      "brier_score": 0.00891982446787922,
      "ece": 0.01604616488006097,
      "recall_at_cost_threshold": 1.0
    },
    "RTGS": {
      "rows": 2,
      "fraud_rows": 0
    },
    "UPI": {
      "rows": 888,
      "fraud_rows": 15,
      "pr_auc": 0.7480812860456822,
      "recall_at_5pct_fpr": 0.8,
      "value_weighted_recall": 0.8062897969044834,
      "brier_score": 0.007469292674459904,
      "ece": 0.006538630817345079,
      "recall_at_cost_threshold": 0.8
    }
  },
  "amount_band": {
    "high": {
      "rows": 57,
      "fraud_rows": 15,
      "pr_auc": 0.899108669108669,
      "recall_at_5pct_fpr": 0.5333333333333333,
      "value_weighted_recall": 1.0,
      "brier_score": 0.08607431332173246,
      "ece": 0.08659231051671921,
      "recall_at_cost_threshold": 1.0
    },
    "low": {
      "rows": 1543,
      "fraud_rows": 11,
      "pr_auc": 0.6926892487087677,
      "recall_at_5pct_fpr": 0.9090909090909091,
      "value_weighted_recall": 0.7278570547969283,
      "brier_score": 0.0035201414755629897,
      "ece": 0.004446415303891243,
      "recall_at_cost_threshold": 0.6363636363636364
    },
    "medium": {
      "rows": 400,
      "fraud_rows": 39,
      "pr_auc": 0.8774016785693481,
      "recall_at_5pct_fpr": 0.8974358974358975,
      "value_weighted_recall": 0.8873515600531103,
      "brier_score": 0.02907076653686321,
      "ece": 0.023944352652761153,
      "recall_at_cost_threshold": 0.8974358974358975
    }
  },
  "hour_band": {
    "day/evening": {
      "rows": 1341,
      "fraud_rows": 53,
      "pr_auc": 0.8355651529965166,
      "recall_at_5pct_fpr": 0.9056603773584906,
      "value_weighted_recall": 0.9754787061386426,
      "brier_score": 0.013181260129341793,
      "ece": 0.008486543584383725,
      "recall_at_cost_threshold": 0.8867924528301887
    },
    "late": {
      "rows": 156,
      "fraud_rows": 0
    },
    "overnight": {
      "rows": 503,
      "fraud_rows": 12,
      "pr_auc": 0.8734591354272205,
      "recall_at_5pct_fpr": 0.9166666666666666,
      "value_weighted_recall": 0.9260163564012163,
      "brier_score": 0.007744578549799873,
      "ece": 0.009286591692903554,
      "recall_at_cost_threshold": 0.8333333333333334
    }
  }
}
```

Confidence intervals use stratified bootstrap resampling of the held-out test set. Slice and baseline scores are descriptive and inherit the dataset's synthetic nature.
