# 📡 Complaint Radar

![Complaint Radar: share of monthly complaints citing US law peaked at 21.7% in September 2025](images/cover.png)

**AI triage for a credit-card complaints team, tested on real CFPB complaints.**
It reads a complaint, finds the root cause, scores its severity, flags risks such as fraud or a vulnerable customer, picks a queue, and decides whether a person must see it first.

[**Live app**](https://complaint-radar-charan.streamlit.app) · [**Business case**](MEMO.md) · [Findings](reports/insights.md)

*The app sleeps when nobody has used it for a while. If you see a "wake up" button, click it and give it a minute.*

## The answer

1. **It is accurate enough to pilot, not to run alone.** It matched the consumer's own category on 68.3% of 1,000 held-out complaints, against a 30.9% baseline.
2. **It is cheap.** $0.23 per 1,000 complaints, 1.6 seconds each.
3. **People stay in control.** About 13% of complaints go to a person first.
4. **It helped surface a wave of templated complaints.** These ended in money back 0.4% of the time, against 17.0% for the rest, so they deserve their own queue.

![The Radar tab of the app, showing the templated complaint wave](images/app_radar.png)

## What this project shows

| Skill | Where to look |
|---|---|
| LLM evaluation: held-out set, baseline, hand-labelled gold set, significance test | [scripts/04_evaluate.py](scripts/04_evaluate.py), [reports/](reports) |
| Prompt iteration measured at each version (55.6% → 68.4% from v1 to v2) | [prompts/](prompts) |
| Data engineering: 61,951 complaints rebuilt from an archive and cross-checked | [scripts/01_build_dataset.py](scripts/01_build_dataset.py) |
| Shipping a working product | [streamlit_app.py](streamlit_app.py) |
| Business communication | [MEMO.md](MEMO.md) |

## Project summary

| | |
|---|---|
| **Question** | Can an LLM triage credit-card complaints accurately enough to automate first-pass sorting, and at what cost? |
| **Decision** | Which complaints to auto-route, and which a person must see first. |
| **Data** | 61,951 CFPB credit-card complaints with consumer narratives, Jan 2025 – Jul 2026 |
| **Model** | Claude Haiku 5.5, structured outputs, prompt caching, effort `low` |
| **Today's process** | An agent reads each complaint, tags it, and routes it by hand. |

## Results in detail

| Check | Result |
|---|---|
| Issue vs the category the **consumer** chose (1,000 held-out complaints) | **68.3%** accuracy (baseline: 30.9%) |
| v1 → v2 prompt (category definitions rebuilt from CFPB's own sub-issue lists) | **55.6% → 68.4%**, +12.8 pts, 95% CI 10.2–15.4, McNemar p < 10⁻²¹ |
| Agreement with my hand labels (30 complaints) | root cause 80% (κ 0.76), fraud flag κ 0.92, severity 73% within ±1 (κ 0.49) |
| Cost and speed | **$0.23 per 1,000 complaints**, 1.6 s median |
| Default human-review policy | **13%** of complaints go to a person first |

![Templated complaint wave](reports/templated_by_month.png)

**Key finding — a templated complaint wave.** In Aug–Oct 2025 the share of complaints citing US law by section
jumped from ~4–5% to **21.7%**, and complaints sharing an identical opening rose to **12.9%** (one opening appears
424 times). Templated complaints ended in monetary relief **0.4%** of the time vs **17.0%** for the rest. The AI's
root-cause spike detector flagged the same months; the plain-text check above confirms it on all 61,951 complaints
without any AI. The wording suggests third-party credit-repair filing (my inference; the data can't prove who filed).
A separate queue for templated complaints would free reviewers for genuine harm.

**Second finding — root cause predicts outcomes, severity does not.** Money back ranges from 30.7% (fees and
interest) to 3.1% (credit reporting). AI severity does not predict monetary relief (AUC 0.51): it measures urgency,
not refundability. Details: [reports/insights.md](reports/insights.md).

## How it was built

1. **Data** — On 14 Aug 2026 the CFPB stopped publishing complaint narratives. They were rebuilt from the CFPB FOIA
   Reading Room archive (exports 9–21) and cross-checked against the live bulk file: 100% of complaint IDs found,
   100% identical issue labels. Narratives exist for 42.2% of credit-card complaints (those whose consumers consented).
   The search API was abandoned after it omitted narratives and returned HTTP 403 ([scripts/archive](scripts/archive)).
2. **Exploration** — [notebooks/01_explore.ipynb](notebooks/01_explore.ipynb) (DuckDB).
3. **Gold set** — 30 complaints labelled by me against a written guide ([LABELING_GUIDE.md](LABELING_GUIDE.md));
   18 of 180 label cells were corrected after a review against the guide; rows 31–100 are a planned extension.
4. **Classifier** — versioned prompts in [prompts/](prompts), JSON-schema outputs, cached results, per-call token logging
   ([scripts/03_classify.py](scripts/03_classify.py)).
5. **Evaluation** — three checks I didn't write: CFPB issue labels, CFPB's Older American / Servicemember tags, and the
   gold set ([scripts/04_evaluate.py](scripts/04_evaluate.py), results in [reports/](reports)).
6. **Iteration** — v1 used my own category definitions; v2 rebuilt them from the CFPB form's sub-issues (fixing 97
   purchase-dispute and 42 identity-theft confusions); v3 fixed a missed discrimination allegation, over-flagging of
   vulnerable customers, and a severity bias (the AI scored higher than me on 20 of 30).
7. **Insights and app** — [scripts/05_insights.py](scripts/05_insights.py), [streamlit_app.py](streamlit_app.py).

## Honest limitations

- CFPB labels are chosen by consumers and are sometimes wrong, so issue accuracy has a ceiling below 100%.
- Macro F1 is lower (0.47) because four categories have 1–6 examples each.
- The gold set is small (30) and v3 was written after seeing v2's gold-set errors, so gold-set gains are indicative;
  the 1,000-complaint hold-out shows no loss of issue accuracy.
- Tightening the vulnerable-customer flag traded recall (80% → 73% on text-detectable cases, 1 complaint of 15) for
  fewer false alarms.
- The legal-threat flag fires on 26.8% of complaints, inflated by templated letters that cite laws; it routes to the
  compliance queue rather than jumping the line.
- US data. The India context below sizes the opportunity; the model has not been tested on Indian complaints.

## India context

RBI's Ombudsman offices received **50,811 credit-card complaints in FY 2024-25 (+20.04% year on year)**, published as a
single product category, at a handling cost of **₹1,582 per complaint**
([RBI Annual Report of the Ombudsman Scheme 2024-25](https://rbi.org.in/Scripts/PublicationsView.aspx?id=23441)).
A root-cause layer shows what sits inside that bucket.

## Reproduce

```bash
uv sync
# narratives: CFPB FOIA archive exports 9-21 into data/raw/foia/
#   https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
curl -L -C - -o data/raw/complaints.csv.zip https://files.consumerfinance.gov/ccdb/complaints.csv.zip
uv run python scripts/01_build_dataset.py
uv run python scripts/03_classify.py --prompt v3 --start 0 --n 5000      # needs ANTHROPIC_API_KEY in .env (~$1.20)
uv run python scripts/04_evaluate.py --prompt v3 --range 1000-2000
uv run python scripts/05_insights.py
uv run python scripts/06_build_app_data.py
uv run streamlit run streamlit_app.py
```

Data: CFPB Consumer Complaint Database (public domain). Complaint narratives are consumer-submitted and unverified.

---
Built by [Charan Narayan](https://github.com/charan22-dev). See also: [Checkout Leak Finder](https://github.com/charan22-dev/checkout-leak), funnel analysis on 4.3 million GA4 events, and [AI Report Builder](https://github.com/charan22-dev/ai-report-builder), weekly sales reports where every AI sentence is checked against the data.
