"""
Complaint Radar - Step 2a: pull complaint metadata (all fields except the
narrative text, which the search endpoint does not return - see 01b).

Run from the repo root:
    uv run python scripts/01_pull_complaints.py

How it works
- The JSON search returns at most 1,000 complaints per request, and the CSV
  export rejects these filters (HTTP 400). So the date range is split into
  windows small enough to hold <= 1,000 complaints each, and every window is
  fetched in one request. No paging, no cursors.
- Each window is saved to data/raw/chunks/ - if the run stops, rerun and it
  resumes where it left off.
- Duplicates are removed by complaint ID.
- Final check: unique complaints downloaded vs the API's own total.
"""

import datetime as dt
import hashlib
import json
import pathlib
import sys
import time

import pandas as pd
import requests

URL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"
BASE = {"product": "Credit card", "has_narrative": "true", "no_aggs": "true"}
START = dt.date(2025, 1, 1)
END = dt.date(2026, 11, 30)
PAGE_MAX = 1000
SAMPLE_SIZE = 5000
SEED = 42

RAW = pathlib.Path("data/raw")
CHUNKS = RAW / "chunks"
CHUNKS.mkdir(parents=True, exist_ok=True)
session = requests.Session()

# API field -> name used in the notebook and later steps
RENAME = {
    "complaint_what_happened": "consumer_complaint_narrative",
    "company_response": "company_response_to_consumer",
    "timely": "timely_response",
}


def get(params: dict) -> dict:
    for attempt in range(5):
        try:
            r = session.get(URL, params=params, timeout=120)
            if r.status_code == 200:
                return r.json()
            print(f"    HTTP {r.status_code}: {r.text[:300]}")
        except requests.RequestException as e:
            print(f"    network error: {e}")
        time.sleep(2 * (attempt + 1))
    sys.exit("Gave up after 5 attempts. Paste this output to Claude.")


def total(hits: dict) -> int:
    t = hits["total"]
    return int(t["value"] if isinstance(t, dict) else t)


def window_params(a: dt.date, b: dt.date) -> dict:
    return {**BASE, "date_received_min": a.isoformat(), "date_received_max": b.isoformat()}


def fetch(a: dt.date, b: dt.date, done: list) -> None:
    """Fetch window [a, b]; split it in half if it holds more than PAGE_MAX."""
    out = CHUNKS / f"{a}_{b}.json"
    if out.exists():
        done.append(len(json.loads(out.read_text())))
        return
    n = total(get({**window_params(a, b), "size": 0})["hits"])
    if n > PAGE_MAX and a < b:
        mid = a + (b - a) // 2
        fetch(a, mid, done)
        fetch(mid + dt.timedelta(days=1), b, done)
        return
    if n > PAGE_MAX:
        print(f"  WARNING: {a} alone has {n} complaints; only {PAGE_MAX} fetched.")
    rows = [h["_source"] for h in get({**window_params(a, b), "size": PAGE_MAX})["hits"]["hits"]] if n else []
    out.write_text(json.dumps(rows))
    done.append(len(rows))
    print(f"  {a} to {b}: {len(rows):>4} complaints   (running total {sum(done):,})")


def main() -> None:
    print("1/4 Asking the API how many complaints match...")
    expected = total(get({**window_params(START, END), "size": 0})["hits"])
    print(f"  expected: {expected:,}")
    if not expected:
        sys.exit("No matches. Check the product name on the CFPB site's filter list.")

    print("2/4 Downloading window by window (about 10-20 min; safe to rerun if it stops)...")
    done: list = []
    fetch(START, END, done)

    print("3/4 Checking the data...")
    rows = [r for f in sorted(CHUNKS.glob("*.json")) for r in json.loads(f.read_text())]
    df = pd.json_normalize(rows).rename(columns=RENAME)
    before = len(df)
    df = df.drop_duplicates("complaint_id")
    dupes = before - len(df)
    df["date_received"] = df["date_received"].astype(str).str[:10]
    df = df[(df["date_received"] >= START.isoformat()) & (df["date_received"] <= END.isoformat())]
    gap = expected - len(df)
    print(f"  rows fetched: {before:,}  |  duplicates removed: {dupes:,}  |  final complaints: {len(df):,}")
    print(f"  expected minus downloaded: {gap:,}")
    if abs(gap) > 0.01 * expected:
        print("  WARNING: download differs from the API count by >1%. Paste this output to Claude.")
    # Note: the search endpoint omits the narrative text. Step 01b fetches it
    # for the 5,000-complaint sample only.

    print("4/4 Saving files...")
    full_path = RAW / "complaints_full.parquet"
    sample_path = RAW / "sample_5000_ids.parquet"
    df.to_parquet(full_path, index=False)
    sample = df.sample(n=min(SAMPLE_SIZE, len(df)), random_state=SEED)
    sample.to_parquet(sample_path, index=False)

    manifest = {
        "source": URL,
        "filters": {**BASE, "date_received_min": START.isoformat(), "date_received_max": END.isoformat()},
        "method": "date windows of <=1,000 complaints, JSON search endpoint, deduplicated by complaint_id",
        "pulled_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "api_expected_count": expected,
        "rows_full": len(df),
        "rows_sample": len(sample),
        "sample_seed": SEED,
        "duplicates_removed": dupes,
        "columns": list(df.columns),
        "sha256_full_parquet": hashlib.sha256(full_path.read_bytes()).hexdigest(),
    }
    pathlib.Path("data/manifest.json").write_text(json.dumps(manifest, indent=2))

    print("\nDone.")
    print(f"  {full_path}  ({len(df):,} rows)")
    print(f"  {sample_path}  ({len(sample):,} rows, narratives fetched next by 01b)")
    print("\nColumns:", ", ".join(df.columns))
    print("\nTop 10 issues in the full pull:")
    print(df["issue"].value_counts().head(10).to_string())


if __name__ == "__main__":
    main()
