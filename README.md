# Complaint Radar

AI triage for a credit-card complaints team: classify, score severity, flag regulatory risk, and route each complaint, measured against labels the complainants chose themselves.

| | |
|---|---|
| **Question** | Can an LLM triage credit-card complaints as accurately as a person, and at what cost per complaint? |
| **Decision** | Whether a complaints team automates first-pass sorting and keeps people for high-risk cases. |
| **Data** | CFPB credit-card complaints with consumer narratives, 1 Jan 2025 – 31 Jul 2026. The CFPB stopped publishing narratives in Aug 2026 (its August export has none); they are rebuilt here from its FOIA Reading Room archive and cross-checked against the current bulk file (`data/manifest.json`). |
| **Success metric** | Issue accuracy and macro F1 against CFPB issue labels, plus cost per 1,000 complaints. |
| **Today's process** | An agent reads each complaint, tags it, and routes it by hand. |

## Reproduce
```bash
uv sync
# narratives: CFPB FOIA archive exports 9-21 (Jan 2025 - Aug 2026) into data/raw/foia/
#   https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
# cross-check: current bulk file (no narratives)
curl -L -C - -o data/raw/complaints.csv.zip https://files.consumerfinance.gov/ccdb/complaints.csv.zip
uv run python scripts/01_build_dataset.py
```

## Status
- [x] Day 1: problem statement, dataset (CFPB FOIA archive + bulk cross-check), exploration
- [ ] Gold set: 100 hand-labelled complaints ([labeling guide](LABELING_GUIDE.md)); first 10 used to calibrate the guide
- [ ] Day 2: classifier (`prompts/v1.txt`, `scripts/03_classify.py`) and evaluation (`scripts/04_evaluate.py`)
