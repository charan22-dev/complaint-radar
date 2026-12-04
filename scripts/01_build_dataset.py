"""
Complaint Radar - Step 2: build the dataset.

Sources (both official CFPB):
1. Narratives: the CFPB FOIA Reading Room archive. On 14 Aug 2026 the CFPB
   stopped publishing complaint narratives and moved everything published up to
   that date into this archive:
   https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
   Files: data/raw/foia/CCDB_Export_*.zip (exports 9-21 cover Jan 2025 - Aug 2026)
2. Cross-check: the current bulk file (no narratives), data/raw/complaints.csv.zip
   https://files.consumerfinance.gov/ccdb/complaints.csv.zip

Run from the repo root:
    uv run python scripts/01_build_dataset.py

Output
- data/raw/complaints_full.parquet          credit-card complaints with narratives, 1 Jan 2025 - 31 Jul 2026
- data/raw/complaints_sample_5000.parquet   reproducible random sample for the AI steps
- data/manifest.json                        sources, hashes, filters, counts, checks
"""

import datetime as dt
import hashlib
import json
import pathlib
import zipfile

import pandas as pd

RAW = pathlib.Path("data/raw")
FOIA = sorted((RAW / "foia").glob("CCDB_Export_*.zip"), key=lambda p: int(p.stem.split("_")[2]))
BULK = RAW / "complaints.csv.zip"
PRODUCT = "Credit card"
START, END = "2025-01-01", "2026-07-31"  # Aug 2026 export holds no narratives (checked: 0 of 7,996 credit-card rows)
SAMPLE_SIZE, SEED = 5000, 42
NARR = "consumer_complaint_narrative"


def snake(cols):
    return (pd.Index(cols).str.strip().str.lower()
            .str.replace(r"[^a-z0-9]+", "_", regex=True).str.strip("_"))


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_filtered(zip_path: pathlib.Path, need_narrative: bool):
    """Stream one zipped CSV in chunks; keep credit-card complaints in the window."""
    parts, scanned = [], 0
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as f:
            for chunk in pd.read_csv(f, dtype=str, chunksize=200_000):
                chunk.columns = snake(chunk.columns)
                scanned += len(chunk)
                d = pd.to_datetime(chunk["date_received"], errors="coerce", format="mixed")
                chunk["date_received"] = d.dt.strftime("%Y-%m-%d")
                keep = chunk["product"].eq(PRODUCT) & chunk["date_received"].between(START, END)
                if need_narrative:
                    keep &= chunk[NARR].fillna("").str.strip().ne("")
                parts.append(chunk[keep])
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    return df, scanned


def main() -> None:
    if not FOIA:
        raise SystemExit("No files in data/raw/foia/ - run the download loop first.")

    print(f"1/4 Reading {len(FOIA)} FOIA archive files (narratives)...")
    frames, scanned_total, per_file = [], 0, {}
    for p in FOIA:
        df, scanned = read_filtered(p, need_narrative=True)
        df["source_file"] = p.name
        df["export_no"] = int(p.stem.split("_")[2])
        frames.append(df)
        scanned_total += scanned
        per_file[p.name] = {"rows_scanned": scanned, "rows_kept": len(df)}
        print(f"  {p.name:<58} scanned {scanned:>9,}  kept {len(df):>7,}")
    df = pd.concat(frames, ignore_index=True)
    before = len(df)
    # a complaint can appear in more than one export; keep the latest export's copy
    df = df.sort_values("export_no").drop_duplicates("complaint_id", keep="last").drop(columns="export_no")
    dupes = before - len(df)
    print(f"  credit-card complaints with narratives: {len(df):,}  (duplicates across files removed: {dupes:,})")

    print("2/4 Cross-checking against the current bulk file...")
    checks = {}
    if BULK.exists():
        bulk, _ = read_filtered(BULK, need_narrative=False)
        bulk_ids = set(bulk["complaint_id"])
        in_bulk = df["complaint_id"].isin(bulk_ids).mean()
        coverage = len(df) / len(bulk_ids) if bulk_ids else float("nan")
        checks = {
            "bulk_credit_card_complaints_same_window": len(bulk_ids),
            "share_of_narrative_ids_found_in_bulk": round(float(in_bulk), 4),
            "share_of_bulk_complaints_with_narrative": round(float(coverage), 4),
        }
        print(f"  bulk file, credit card, same window: {len(bulk_ids):,} complaints")
        print(f"  narrative complaints also in the bulk file: {in_bulk:.1%}  (expect ~100%)")
        print(f"  share of all complaints that have a public narrative: {coverage:.1%}")
        same = df.merge(bulk[["complaint_id", "issue"]], on="complaint_id", suffixes=("", "_bulk"))
        agree = (same["issue"] == same["issue_bulk"]).mean() if len(same) else float("nan")
        checks["issue_label_agreement_with_bulk"] = round(float(agree), 4)
        print(f"  issue label identical in both sources: {agree:.1%}")
    else:
        print("  (bulk file not found - skipped)")

    print("3/4 Saving...")
    full_path = RAW / "complaints_full.parquet"
    sample_path = RAW / "complaints_sample_5000.parquet"
    df.to_parquet(full_path, index=False)
    sample = df.sample(n=min(SAMPLE_SIZE, len(df)), random_state=SEED)
    sample.to_parquet(sample_path, index=False)

    lengths = sample[NARR].str.len()
    manifest = {
        "narrative_source": "CFPB FOIA Reading Room - Consumer Complaint Database Narratives Archive",
        "narrative_files": {p.name: {**per_file[p.name], "sha256": sha256(p)} for p in FOIA},
        "crosscheck_source": "https://files.consumerfinance.gov/ccdb/complaints.csv.zip",
        "filters": {"product": PRODUCT, "date_received": [START, END], "has_narrative": True},
        "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "rows_scanned": scanned_total,
        "rows_full": len(df),
        "duplicates_removed": dupes,
        "checks": checks,
        "rows_sample": len(sample),
        "sample_seed": SEED,
        "sample_mean_narrative_chars": round(float(lengths.mean())),
        "columns": list(df.columns),
    }
    pathlib.Path("data/manifest.json").write_text(json.dumps(manifest, indent=2))

    print("4/4 Summary")
    print(f"  {full_path}  ({len(df):,} rows)")
    print(f"  {sample_path}  ({len(sample):,} rows)")
    print(f"  narrative length (sample): mean {lengths.mean():,.0f} chars, median {lengths.median():,.0f}, "
          f"95th pct {lengths.quantile(0.95):,.0f}  (~{lengths.mean() / 4:,.0f} tokens on average)")
    print("\nTop 10 issues:")
    print(df["issue"].value_counts().head(10).to_string())


if __name__ == "__main__":
    main()
