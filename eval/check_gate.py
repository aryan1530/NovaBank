"""Fail CI if the XGBoost ensemble underperforms the prior-only baseline."""
import json
from pathlib import Path

report = json.loads((Path(__file__).parent / "report.json").read_text(encoding="utf-8"))
model_score = report["summary"]["pr_auc"]
baseline = report["baselines"]["dummy_prior"]["pr_auc"]
if model_score < baseline:
    raise SystemExit(f"PR-AUC {model_score:.6f} is below dummy baseline {baseline:.6f}")
print(f"PR-AUC gate passed: {model_score:.6f} >= dummy baseline {baseline:.6f}")
