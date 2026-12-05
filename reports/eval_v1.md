# Evaluation - prompt v1

Complaints scored: 1,000 (API errors/refusals excluded: 0)

## 1. Issue vs the category the consumer chose (CFPB label)

| Metric | Value |
|---|---|
| Accuracy | 52.9% |
| Macro F1 (every category counts equally) | 0.392 |
| Weighted F1 | 0.562 |
| Baseline: always guess the biggest category | 28.2% |

| Issue | Support | Precision | Recall | F1 |
|---|---|---|---|---|
| Problem with a purchase shown on your statement | 282 | 0.84 | 0.59 | 0.69 |
| Fees or interest | 117 | 0.78 | 0.77 | 0.77 |
| Getting a credit card | 114 | 0.70 | 0.39 | 0.50 |
| Other features, terms, or problems | 107 | 0.46 | 0.24 | 0.32 |
| Closing your account | 87 | 0.70 | 0.63 | 0.66 |
| Problem when making payments | 59 | 0.56 | 0.51 | 0.53 |
| Incorrect information on your report | 57 | 0.30 | 0.82 | 0.44 |
| Advertising and marketing, including promotional offers | 52 | 0.68 | 0.54 | 0.60 |
| Trouble using your card | 51 | 0.53 | 0.53 | 0.53 |
| Problem with a company's investigation into an existing problem | 42 | 0.01 | 0.05 | 0.02 |
| Struggling to pay your bill | 19 | 0.59 | 0.68 | 0.63 |
| Improper use of your report | 6 | 0.12 | 0.33 | 0.18 |
| Credit monitoring or identity theft protection services | 4 | 0.00 | 0.00 | 0.00 |
| Problem with fraud alerts or security freezes | 2 | 0.00 | 0.00 | 0.00 |
| Unable to get your credit report or credit score | 1 | 0.00 | 0.00 | 0.00 |

![confusion matrix](confusion_v1.png)

## 2. vulnerable_customer flag vs CFPB's own tags

| Metric | Value |
|---|---|
| Tagged complaints (Older American / Servicemember) | 193 |
| Share of tagged complaints the flag catches (recall) | 13.0% |
| Flag rate on untagged complaints | 8.8% |

Note: tags come from the consumer's profile, not the text, so some tagged consumers never mention it - recall here is a lower bound.

## 3. Gold set

Not scored yet: finish data/labels/gold_100.xlsx and run `scripts/03_classify.py --set gold --prompt v1`.

## 4. Cost and speed (measured from logged tokens)

| Metric | Value |
|---|---|
| Total cost | $0.2049 |
| Cost per 1,000 complaints | $0.205 |
| Median latency per complaint | 2.3s |
| Tokens | {"input_tokens": 438505, "output_tokens": 256780, "cache_write_tokens": 3233, "cache_read_tokens": 3229767} |

## 5. Low-confidence share

3.1% of complaints marked low confidence; accuracy on high-confidence ones: 60.1%
