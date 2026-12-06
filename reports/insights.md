# Complaint Radar - insights (prompt v3, 5,000-complaint sample)

## 1. Does AI severity predict monetary relief?

| Severity | Complaints | Closed with monetary relief |
|---|---|---|
| 1 | 94 | 3.2% |
| 2 | 355 | 13.0% |
| 3 | 2259 | 16.7% |
| 4 | 1969 | 16.8% |
| 5 | 323 | 14.6% |

AUC (severity -> monetary relief): **0.51** (0.5 = no better than chance).
Severity measures urgency of harm, not whether the harm is refundable, so it should not be used to predict payouts.

## 2. Root cause predicts outcome

Money-back rate ranges from 30.7% (fees_interest) to 3.1% (credit_reporting).

![root cause outcome](root_cause_outcome.png)

## 3. Early warnings: root-cause share up >=50% vs previous 3 months (min 12 complaints)

| Month | Root cause | Complaints | Share | Prev. 3-month avg | Ratio |
|---|---|---|---|---|---|
| 2025-09 | credit_reporting | 108 | 34.1% | 14.7% | 2.32x |
| 2026-02 | service_failure | 13 | 9.9% | 5.3% | 1.86x |
| 2025-08 | credit_reporting | 64 | 20.8% | 11.5% | 1.81x |
| 2025-06 | service_failure | 15 | 4.9% | 2.9% | 1.71x |
| 2025-12 | service_failure | 14 | 5.5% | 3.6% | 1.54x |
| 2026-06 | payment_processing | 18 | 8.1% | 5.3% | 1.52x |
| 2025-12 | payment_processing | 19 | 7.5% | 5.0% | 1.5x |
| 2025-11 | service_failure | 16 | 5.2% | 3.5% | 1.5x |

## 4. Independent check (no AI): a templated complaint wave

Across all 61,951 complaints, templated text peaked at 12.9% in 2025-09 and law-citing complaints at 21.7% in 2025-09 (baseline about 4-5%). Templated complaints ended in monetary relief 0.4% of the time vs 17.0% for the rest.

Interpretation (inference, not proven by the data): the wording suggests third-party credit-repair filing. A triage rule that detects templates and routes them to a separate queue would free reviewers for genuine harm.

![templated by month](templated_by_month.png)

## 5. India context (RBI Ombudsman Annual Report 2024-25)

| Metric | Value |
|---|---|
| Complaints under RB-IOS, FY 2024-25 | 1,334,244 |
| Credit-card complaints at the Ombudsman offices | 50,811 (17.1% of 296,321) |
| Growth in credit-card complaints, year on year | 20.04% |
| RBI's cost of handling one complaint at an Ombudsman office | Rs 1,582 |

RBI publishes credit-card complaints as one product category. A root-cause layer like this one shows what sits inside that bucket.

Source: https://rbi.org.in/Scripts/PublicationsView.aspx?id=23441
