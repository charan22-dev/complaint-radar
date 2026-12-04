"""Create the 100-complaint gold set to label by hand.

Run:  uv run python scripts/02_make_label_set.py
Then open data/labels/gold_100.csv in Excel/Numbers, fill the 4 empty columns
using LABELING_GUIDE.md, and save as CSV (same name).
"""
import pathlib
import pandas as pd

SRC = pathlib.Path("data/raw/complaints_sample_5000.parquet")
OUT = pathlib.Path("data/labels/gold_100.csv")
SEED = 7  # different seed from the 5,000 sample draw

if OUT.exists():
    raise SystemExit(f"{OUT} already exists - not overwriting your labels.")

df = pd.read_parquet(SRC)
gold = df.sample(n=100, random_state=SEED)[
    ["complaint_id", "consumer_complaint_narrative"]
].rename(columns={"consumer_complaint_narrative": "narrative"})
# CFPB issue/tags deliberately hidden so they don't bias your labels.
for col in ["severity", "root_cause", "risk_flags", "notes"]:
    gold[col] = ""
OUT.parent.mkdir(parents=True, exist_ok=True)
gold.to_csv(OUT, index=False)
print(f"Wrote {OUT} ({len(gold)} rows). Label it with LABELING_GUIDE.md.")
