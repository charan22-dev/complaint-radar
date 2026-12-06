"""
Complaint Radar - Step 6: build the small, committed data files the Streamlit app reads.

Run from the repo root (free, no API calls):
    uv run python scripts/06_build_app_data.py

The raw CFPB files stay out of git; the app only needs:
- app_data/classified.csv   5,000 complaints: CFPB labels + v3 AI fields (no narrative text)
- app_data/templated_by_month.csv  the no-AI templated-wave check on all complaints
- app_data/metrics.json     headline evaluation numbers (from reports/eval_*.md runs)
- app_data/templates.json   known template openings, for the app's templated-filing warning
"""

import json
import pathlib
import shutil

import pandas as pd

ROOT = pathlib.Path(".")
OUT = ROOT / "app_data"
OUT.mkdir(exist_ok=True)

p = pd.read_parquet(ROOT / "data/preds/v3_sample_0-5000.parquet")
t = pd.read_parquet(ROOT / "data/raw/complaints_sample_5000.parquet")
m = p.merge(t, on="complaint_id", suffixes=("_ai", ""))
cols = ["complaint_id", "date_received", "company", "issue", "issue_ai", "root_cause", "severity",
        "fraud", "discrimination", "vulnerable_customer", "legal_threat", "route_to", "confidence",
        "summary", "company_response_to_consumer", "tags"]
m[cols].rename(columns={"issue": "issue_cfpb"}).to_csv(OUT / "classified.csv", index=False)
shutil.copy(ROOT / "reports/templated_by_month.csv", OUT / "templated_by_month.csv")

# Known template openings (same normalised first 160 characters in >= 5 complaints), for the app's
# "templated filing" warning. Normalisation must match normalise() in streamlit_app.py.
f = pd.read_parquet(ROOT / "data/raw/complaints_full.parquet")
key = (f["consumer_complaint_narrative"].fillna("").str.lower()
       .str.replace(r"x{2,}|\d|[^a-z ]", " ", regex=True).str.replace(r"\s+", " ", regex=True).str.strip().str[:160])
vc = key[key.str.len() > 60].value_counts()
templates = vc[vc >= 5]
(OUT / "templates.json").write_text(json.dumps({"min_repeats": 5, "templates": {k: int(v) for k, v in templates.items()}}))

# Headline numbers, copied from the evaluation runs (reports/eval_*.md and the gold-set output).
metrics = {
    "model": "claude-haiku-5-5", "effort": "low", "prompt": "v3",
    "holdout_rows": "1000-2000",
    "issue_accuracy_holdout": {"v1": 55.6, "v2": 68.4, "v3": 68.3},
    "macro_f1_holdout": {"v1": 0.438, "v2": 0.444, "v3": 0.474},
    "baseline_majority_class": 28.2,
    "v1_vs_v2_mcnemar": {"v2_right_v1_wrong": 158, "v1_right_v2_wrong": 30, "gain_pts": 12.8, "ci95": [10.2, 15.4]},
    "gold_n": 30,
    "gold_v3": {"severity_exact": 40.0, "severity_within_1": 73.3, "severity_kappa_qw": 0.49,
                "root_cause_agreement": 80.0, "root_cause_kappa": 0.76, "fraud_kappa": 0.92,
                "legal_threat_kappa": 0.71, "vulnerable_kappa": 0.65},
    "cost_per_1000_usd": 0.23, "median_latency_s": 1.6,
    "complaints_total": 61951, "sample": 5000,
}
(OUT / "metrics.json").write_text(json.dumps(metrics, indent=2))
print(f"Wrote {OUT}/classified.csv ({len(m):,} rows), templated_by_month.csv, metrics.json")
