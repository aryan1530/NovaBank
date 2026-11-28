import numpy as np

from run_eval import (bootstrap_pr_auc_ci, expected_calibration_error, expected_cost,
                      recall_at_fpr, value_weighted_recall)


def test_cost_threshold_accounts_for_fraud_amount_and_false_positive_cost():
    result = expected_cost([1, 0], np.array([0.7, 0.8]), np.array([1000, 20]), 1.0, 2500.0)
    assert result["threshold"] == 1.0
    assert result["expected_cost"] == 1000.0


def test_calibration_and_value_metrics_are_bounded():
    assert expected_calibration_error([0, 1], np.array([0.1, 0.9])) < 0.11
    assert value_weighted_recall([1, 1], np.array([0.8, 0.2]), np.array([100, 900]), 0.5) == 0.1
    assert 0 <= recall_at_fpr([1, 1, 0, 0], np.array([0.9, 0.7, 0.3, 0.1])) <= 1


def test_bootstrap_pr_auc_interval_is_reproducible():
    labels = [1, 0, 1, 0, 1, 0]
    scores = np.array([0.9, 0.8, 0.7, 0.2, 0.4, 0.1])
    first = bootstrap_pr_auc_ci(labels, scores, samples=30, seed=7)
    second = bootstrap_pr_auc_ci(labels, scores, samples=30, seed=7)
    assert first == second
    assert 0 <= first[0] <= first[1] <= 1
