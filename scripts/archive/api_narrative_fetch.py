"""
Complaint Radar - Step 2b: fetch the narrative text for the 5,000-complaint sample.

The CFPB search endpoint returns every field except the consumer's narrative,
so this script requests each sampled complaint individually.

Run from the repo root (after 01_pull_complaints.py):
    uv run python scripts/01b_fetch_narratives.py

- 4 requests at a time, about 10-20 minutes in total.
- Each complaint is cached in data/raw/narratives/ - safe to stop and rerun.
- Output: data/raw/complaints_sample_5000.parquet (metadata + narrative).
"""

import json
import pathlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests

URL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/{}"
RAW = pathlib.Path("data/raw")
CACHE = RAW / "narratives"
CACHE.mkdir(parents=True, exist_ok=True)
WORKERS = 4
FIELD = "complaint_what_happened"
session = requests.Session()


def find_field(obj):
    """Return the narrative wherever it sits in the response JSON."""
    if isinstance(obj, dict):
        if FIELD in obj:
            return obj[FIELD]
        for v in obj.values():
            found = find_field(v)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_field(v)
            if found is not None:
                return found
    return None


def fetch(cid: str) -> str | None:
    out = CACHE / f"{cid}.json"
    if out.exists():
        return json.loads(out.read_text())["narrative"]
    for attempt in range(5):
        try:
            r = session.get(URL.format(cid), timeout=60)
            if r.status_code == 200:
                narrative = find_field(r.json())
                out.write_text(json.dumps({"narrative": narrative}))
                return narrative
            if r.status_code == 404:
                out.write_text(json.dumps({"narrative": None}))
                return None
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def main() -> None:
    sample = pd.read_parquet(RAW / "sample_5000_ids.parquet")
    ids = sample["complaint_id"].astype(str).tolist()

    # Probe one complaint first so a wrong endpoint fails in seconds, not minutes.
    probe = session.get(URL.format(ids[0]), timeout=60)
    print(f"Probe complaint {ids[0]}: HTTP {probe.status_code}")
    if probe.status_code != 200 or find_field(probe.json()) is None:
        print(probe.text[:1500])
        sys.exit("Narrative not found in the probe response. Paste this output to Claude.")

    print(f"Fetching {len(ids):,} narratives with {WORKERS} parallel requests...")
    results: dict = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(fetch, cid): cid for cid in ids}
        for i, f in enumerate(as_completed(futures), 1):
            results[futures[f]] = f.result()
            if i % 250 == 0 or i == len(ids):
                print(f"  {i:,}/{len(ids):,}")

    sample["consumer_complaint_narrative"] = sample["complaint_id"].astype(str).map(results)
    has_text = sample["consumer_complaint_narrative"].fillna("").str.strip().ne("")
    missing = int((~has_text).sum())
    print(f"\nWith narrative: {int(has_text.sum()):,}  |  missing: {missing:,}")
    if missing > 50:
        print("WARNING: more than 1% missing. Rerun once (cached ones are skipped); if still high, paste this to Claude.")
    sample = sample[has_text]
    sample.to_parquet(RAW / "complaints_sample_5000.parquet", index=False)

    lengths = sample["consumer_complaint_narrative"].str.len()
    print(f"Saved data/raw/complaints_sample_5000.parquet ({len(sample):,} rows)")
    print(f"Narrative length: mean {lengths.mean():,.0f} chars, median {lengths.median():,.0f}, "
          f"95th pct {lengths.quantile(0.95):,.0f}  (~{lengths.mean()/4:,.0f} tokens on average)")

    manifest_path = pathlib.Path("data/manifest.json")
    manifest = json.loads(manifest_path.read_text())
    manifest["narratives"] = {
        "endpoint": URL.format("<complaint_id>"),
        "sample_with_narrative": len(sample),
        "missing": missing,
        "mean_chars": round(float(lengths.mean())),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
