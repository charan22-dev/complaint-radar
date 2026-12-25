# Memo: automating first-pass complaint triage

**To:** Head of Customer Operations / Compliance, credit-card business
**From:** Charan Narayan · **Date:** December 2026 · **Evidence:** [Complaint Radar](README.md)

## Recommendation

Pilot AI first-pass triage on credit-card complaints with a **human-first rule for about 13% of cases**, and open a
**separate queue for templated complaints**. Run it alongside manual triage for 8 weeks before switching over.

## Why

1. **It sorts accurately enough to route.** On 1,000 unseen CFPB complaints the model matched the category the
   consumer chose 68% of the time (baseline 31%), and matched human labels on root cause 80% of the time and on fraud
   near-perfectly (κ 0.92). Routing needs the right queue, not a perfect label.
2. **It is cheap and fast.** $0.23 per 1,000 complaints, 1.6 seconds each.
3. **It finds what the category field hides.** A wave of templated, law-citing complaints (up to 12.9% of a month's
   volume in Sep 2025) ended in money back 0.4% of the time vs 17% for the rest. Spotting it early would have let
   reviewers focus on genuine harm during the peak.
4. **It knows its limits.** Severity 5, low confidence, alleged discrimination and vulnerable customers always go to a
   person. Root cause, not severity, predicts which complaints end in a payout, so payout forecasting should use root cause.

## What it could save (illustrative — every assumption stated)

| Assumption | Value | Basis |
|---|---|---|
| Credit-card complaints per year | 37,570 | IndusInd Bank, [Integrated Annual Report 2025-26](https://www.indusind.bank.in/content/dam/indusind-corporate/generic/IndusInd_Bank_Integrated_Report_2025-26.pdf), "Disclosure relating to Complaints" (example of an Indian card issuer's volume) |
| Manual first-pass triage time | 4 minutes | Assumption — replace with your own time study |
| Share auto-routed | 87% | Default policy on 5,000 CFPB complaints |

**Result:** 37,570 × 87% × 4 min ≈ **2,200 reviewer hours a year (about 1 full-time person)**, for about **$9 a year
in model cost**. Each extra minute of manual triage time adds roughly 550 hours.

## Risks and controls

| Risk | Control |
|---|---|
| Misrouted complaint | Pilot in shadow mode; measure queue-level accuracy weekly against reviewer decisions |
| Missed vulnerable customer or discrimination | Always human-first; monitor flag recall on a weekly labelled sample |
| Model drift or prompt change | Versioned prompts; re-run the fixed 1,000-complaint test set before any change goes live |
| Data protection | Redact identifiers before sending; keep the vendor's no-training and retention terms on file |
| US data, Indian customers | Re-test on a labelled sample of your own complaints, including Hindi/Hinglish, before go-live |

## Next steps

1. Label 200 of your own complaints (2 reviewers, measure their agreement) to set the accuracy bar.
2. Shadow-run for 8 weeks; compare queue accuracy and reviewer hours.
3. Go live on the 87% auto-route share only if queue accuracy meets the bar set in step 1.
