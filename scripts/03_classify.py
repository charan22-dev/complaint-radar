"""
Complaint Radar - Step 3: classify complaints with Claude.

Usage (from the repo root):
    uv run python scripts/03_classify.py --dry-run            # no API call: shows the request and estimated cost
    uv run python scripts/03_classify.py --n 20               # smoke test (about $0.005)
    uv run python scripts/03_classify.py --n 1000             # evaluation run
    uv run python scripts/03_classify.py --set gold           # the 100 hand-labelled complaints
    uv run python scripts/03_classify.py --start 1000 --n 1000 --prompt v2   # fresh hold-out rows 1000-1999
    uv run python scripts/03_classify.py --n 5000             # full sample

Needs ANTHROPIC_API_KEY in a .env file at the repo root (git-ignored).

Design
- Prompt is versioned: prompts/<version>.txt. Changing it means a new version, never an edit.
- Output is constrained to a JSON schema (structured outputs), so every result parses.
- The system prompt is cached (prompt caching), so repeated instructions cost a tenth.
- Every result is saved to data/preds/<version>/<complaint_id>.json the moment it returns:
  reruns never pay twice, and an interrupted run resumes where it stopped.
- Token usage and latency are logged per call, so cost per complaint is measured, not estimated.
"""

import argparse
import json
import os
import pathlib
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

ROOT = pathlib.Path(".")
SAMPLE = ROOT / "data/raw/complaints_sample_5000.parquet"
GOLD = ROOT / "data/labels/gold_100.xlsx"
NARR = "consumer_complaint_narrative"

# Claude Haiku 5.5 list prices, USD per million tokens (prompts under 100K tokens).
# Source: https://platform.claude.com/docs/en/about-claude/pricing (checked 5 Dec 2026)
PRICE = {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01}

ISSUES = [
    "Problem with a purchase shown on your statement",
    "Other features, terms, or problems",
    "Fees or interest",
    "Getting a credit card",
    "Closing your account",
    "Incorrect information on your report",
    "Problem when making payments",
    "Advertising and marketing, including promotional offers",
    "Trouble using your card",
    "Problem with a company's investigation into an existing problem",
    "Struggling to pay your bill",
    "Improper use of your report",
    "Credit monitoring or identity theft protection services",
    "Problem with fraud alerts or security freezes",
    "Unable to get your credit report or credit score",
]
ROOT_CAUSES = ["fraud_not_resolved", "dispute_mishandled", "fees_interest", "credit_reporting",
               "account_closed_or_limit", "payment_processing", "rewards_promo", "collections_conduct",
               "application_approval", "service_failure", "other"]
ROUTES = ["fraud", "disputes", "billing_payments", "account_services", "collections", "compliance"]

SCHEMA = {
    "type": "object",
    "properties": {
        "issue": {"type": "string", "enum": ISSUES},
        "root_cause": {"type": "string", "enum": ROOT_CAUSES},
        "severity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "fraud": {"type": "boolean"},
        "discrimination": {"type": "boolean"},
        "vulnerable_customer": {"type": "boolean"},
        "legal_threat": {"type": "boolean"},
        "route_to": {"type": "string", "enum": ROUTES},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "summary": {"type": "string"},
    },
    "required": ["issue", "root_cause", "severity", "fraud", "discrimination", "vulnerable_customer",
                 "legal_threat", "route_to", "confidence", "summary"],
    "additionalProperties": False,
}


def load_complaints(which: str, n: int, start: int = 0) -> pd.DataFrame:
    sample = pd.read_parquet(SAMPLE)
    if which == "gold":
        ids = pd.read_excel(GOLD, sheet_name="label", dtype=str)["complaint_id"]
        return sample[sample["complaint_id"].isin(ids)]
    return sample.iloc[start:start + n]  # the sample is already a random draw (seed 42)


def normalise(rec: dict) -> dict:
    """Enums are constrained but capitalisation isn't guaranteed - map back to canonical values."""
    def canon(value, options):
        if isinstance(value, str):
            for o in options:
                if o.lower() == value.lower():
                    return o
        return value
    rec["issue"] = canon(rec.get("issue"), ISSUES)
    rec["root_cause"] = canon(rec.get("root_cause"), ROOT_CAUSES)
    rec["route_to"] = canon(rec.get("route_to"), ROUTES)
    rec["confidence"] = canon(rec.get("confidence"), ["high", "medium", "low"])
    return rec


def classify_one(client, system_text, args, cid, narrative, out_dir):
    out = out_dir / f"{cid}.json"
    if out.exists():
        return json.loads(out.read_text())
    import anthropic
    for attempt in range(6):
        try:
            t0 = time.time()
            resp = client.messages.create(
                model=args.model,
                max_tokens=2000,  # thinking tokens count toward this
                system=[{"type": "text", "text": system_text, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": f"Complaint:\n{narrative}"}],
                output_config={"effort": args.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
            )
            latency = time.time() - t0
            u = resp.usage
            usage = {
                "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
                "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
                "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
            }
            rec = {"complaint_id": cid, "stop_reason": resp.stop_reason, "latency_s": round(latency, 2), **usage}
            if resp.stop_reason in ("refusal", "max_tokens"):
                rec["error"] = resp.stop_reason
            else:
                text = next(b.text for b in resp.content if b.type == "text")
                rec.update(normalise(json.loads(text)))
            out.write_text(json.dumps(rec))
            return rec
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
            wait = min(60, 2 ** attempt + random.random())
            print(f"  retry {attempt + 1} for {cid} in {wait:.0f}s ({type(e).__name__})")
            time.sleep(wait)
        except anthropic.APIStatusError as e:
            if e.status_code in (429, 500, 502, 503, 529):
                time.sleep(min(60, 2 ** attempt + random.random()))
                continue
            raise
    return {"complaint_id": cid, "error": "gave_up"}


def cost(df: pd.DataFrame) -> dict:
    tok = {k: int(df.get(c, pd.Series(dtype=float)).fillna(0).sum()) for k, c in
           [("input", "input_tokens"), ("output", "output_tokens"),
            ("cache_write", "cache_write_tokens"), ("cache_read", "cache_read_tokens")]}
    usd = sum(tok[k] * PRICE[k] / 1e6 for k in tok)
    return {"tokens": tok, "usd": usd, "usd_per_1000": usd / max(len(df), 1) * 1000}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["sample", "gold"], default="sample")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--start", type=int, default=0, help="first row of the 5,000 sample to use")
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    system_text = (ROOT / "prompts" / f"{args.prompt}.txt").read_text()
    df = load_complaints(args.set, args.n, args.start)
    out_dir = ROOT / "data/preds" / args.prompt
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [r for r in df.itertuples() if not (out_dir / f"{r.complaint_id}.json").exists()]

    sys_tok = len(system_text) // 4
    avg_narr_tok = int(df[NARR].str.len().mean() / 4)
    est = len(todo) * ((sys_tok * PRICE["cache_read"] + avg_narr_tok * PRICE["input"] + 300 * PRICE["output"]) / 1e6)
    print(f"Prompt {args.prompt} (~{sys_tok:,} tokens, cached) | model {args.model} | effort {args.effort}")
    print(f"{len(df):,} complaints selected, {len(df) - len(todo):,} already done, {len(todo):,} to call")
    print(f"Estimated cost for this run: ~${est:.3f}")
    if args.dry_run:
        print("\n--dry-run: no API calls made.")
        return

    # The project's .env always wins over any ANTHROPIC_API_KEY already set in the shell.
    try:
        from dotenv import load_dotenv
        load_dotenv(override=True)
    except ImportError:
        pass
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    print(f"Using API key {key[:10]}… ({len(key)} chars) from .env")
    if not key:
        sys.exit("ANTHROPIC_API_KEY not set. Put it in a .env file: ANTHROPIC_API_KEY=sk-ant-...")
    import anthropic
    client = anthropic.Anthropic(max_retries=2)

    # Warm the cache with one call first, so the parallel calls read it instead of each writing it.
    narr = dict(zip(df["complaint_id"], df[NARR]))
    if todo:
        first = todo.pop(0)
        classify_one(client, system_text, args, first.complaint_id, narr[first.complaint_id], out_dir)
    done = 1
    with ThreadPoolExecutor(args.workers) as pool:
        futs = [pool.submit(classify_one, client, system_text, args, r.complaint_id, narr[r.complaint_id], out_dir)
                for r in todo]
        for f in as_completed(futs):
            f.result()
            done += 1
            if done % 50 == 0:
                print(f"  {done:,}/{len(todo) + 1:,}")

    rows = [json.loads((out_dir / f"{cid}.json").read_text()) for cid in df["complaint_id"]
            if (out_dir / f"{cid}.json").exists()]
    res = pd.DataFrame(rows)
    tag = f"{args.start}-{args.start + len(df)}" if args.set == "sample" else "gold"
    out_file = ROOT / "data/preds" / f"{args.prompt}_{args.set}_{tag}.parquet" if args.set == "sample" \
        else ROOT / "data/preds" / f"{args.prompt}_gold.parquet"
    res.to_parquet(out_file, index=False)
    c = cost(res)
    errors = int(res["error"].notna().sum()) if "error" in res else 0
    print(f"\nSaved {out_file} ({len(res):,} rows, {errors} errors)")
    print(f"Tokens: {c['tokens']}")
    print(f"Cost: ${c['usd']:.4f} total | ${c['usd_per_1000']:.3f} per 1,000 complaints")
    print(f"Latency: median {res['latency_s'].median():.1f}s per call")


if __name__ == "__main__":
    main()
