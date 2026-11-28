import unittest
from pydantic import ValidationError

from app import Features, health, predict, prometheus_metrics


class FraudPredictionTests(unittest.TestCase):
    def test_saved_model_is_loaded(self):
        self.assertTrue(health()["modelLoaded"])

    def test_high_risk_features_return_a_bounded_score_and_reasons(self):
        result = predict(Features(amount=250000, channel="IMPS", hour=2, frequency_1h=6, new_payee=1))
        self.assertGreaterEqual(result["score"], 0.0)
        self.assertLessEqual(result["score"], 1.0)
        self.assertIn("rule:high_amount", result["reasons"])
        self.assertIn("rule:off_hours", result["reasons"])
        self.assertIn("rule:velocity", result["reasons"])
        self.assertTrue(any(reason.startswith("model:") for reason in result["reasons"]))
        self.assertGreaterEqual(result["threshold"], 0.0)
        self.assertLessEqual(result["threshold"], 1.0)

    def test_rejects_invalid_feature_ranges(self):
        with self.assertRaises(ValidationError):
            Features(amount=-1)
        with self.assertRaises(ValidationError):
            Features(amount=25, hour=24)
        with self.assertRaises(ValidationError):
            Features(amount=25, new_payee=2)

    def test_prometheus_endpoint_exposes_prediction_metrics(self):
        predict(Features(amount=150, channel="UPI"))
        body = prometheus_metrics().body.decode()
        self.assertIn("novabank_fraud_score_bucket", body)
        self.assertIn("novabank_fraud_predict_seconds_count", body)


if __name__ == "__main__":
    unittest.main()
