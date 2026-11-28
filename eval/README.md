# Golden evaluation fixtures

Regenerate the checked-in fixtures with:

```powershell
python eval/generate_golden.py
```

`golden/fraud_v1.csv` contains 200 synthetic, manually labeled model scenarios: 40 each for velocity, new payee plus high amount, off-hours, normal activity, and edge cases. `label` is the intended synthetic outcome (`1` fraud-like, `0` legitimate-like). The feature columns use the inference contract; `hour` is in Asia/Kolkata time. These cases are targeted examples, not a representative sample, and their labels must not be used to claim model accuracy.

`golden/assistant_v1.csv` contains 150 synthetic utterances with expected deterministic intent labels. The transaction-service test suite checks these labels against the assistant classifier. This evaluates routing behavior only; it does not evaluate an LLM or conversational quality.

Run `python eval/run_eval.py` (or `python ml-fraud/train.py`) to train the configured five-seed calibrated ensemble and write `eval/report.json`, `eval/report.md`, and deployment artifacts under `ml-fraud/models/`. The report includes PR-AUC and its stratified bootstrap 95% interval, recall at 5% FPR, amount-weighted recall, Brier score, ECE, per-seed mean ± standard deviation, dummy/logistic/amount baselines, and channel/amount/hour slices. The threshold is chosen from validation expected cost using the configured false-negative value cost and false-positive cost. MLflow records the Git SHA, config, seed, metrics, model, and calibrator when installed.

The CI gate compares ensemble PR-AUC with the prior-only dummy baseline. Do not calculate or report performance from these hand-authored golden rows as if they were an independent representative test set.
