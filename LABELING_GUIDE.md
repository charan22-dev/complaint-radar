# Labeling guide (gold set)

The AI classifier will use these exact definitions, so the gold labels and the model are scored on the same rules.
Label each complaint from the narrative only. If two root causes fit, pick the one the consumer most wants fixed.

## Severity (1–5)
| Score | Meaning | Typical signs |
|---|---|---|
| 1 | Minor annoyance, no money lost | Rude agent, slow reply, confusing letter |
| 2 | Small or already-fixed harm | Under $100 at stake, or the bank already fixed it and the consumer wants an explanation |
| 3 | Real unresolved harm | $100–$1,000 at stake, credit report wrong, dispute denied, still unresolved |
| 4 | Serious or ongoing harm | Over $1,000, repeated failed attempts, collections or credit damage, account closed with money held |
| 5 | Urgent: needs a person today | Large fraud loss, vulnerable customer harmed, alleged discrimination, explicit legal action, hardship (can't pay rent/medical) |

## Root cause (pick one)
| Code | Use when |
|---|---|
| `fraud_not_resolved` | Unauthorized charges, identity theft, account takeover not refunded or not investigated |
| `dispute_mishandled` | Purchase dispute or chargeback denied, ignored, or reversed |
| `fees_interest` | Unexpected fees, interest, APR changes, late fees |
| `credit_reporting` | Wrong information sent to credit bureaus, hard inquiries |
| `account_closed_or_limit` | Account closed, frozen, or credit limit cut |
| `payment_processing` | Payment not credited, autopay failure, misapplied payment |
| `rewards_promo` | Rewards, bonus, or promotional rate not honored |
| `collections_conduct` | Debt collection calls, threats, harassment, settlement problems |
| `application_approval` | Application denied, unclear approval, identity verification at sign-up |
| `service_failure` | Only problem is being unable to get help (no substantive issue above) |
| `other` | None of the above (write a note) |

## Risk flags (zero or more, separated by `;`)
| Flag | Use when the narrative says or clearly shows |
|---|---|
| `fraud` | Unauthorized activity or identity theft |
| `discrimination` | Treatment linked to race, sex, age, religion, national origin, disability, etc. |
| `vulnerable_customer` | Older adult, servicemember, disability, serious illness, bereavement, financial hardship |
| `legal_threat` | Mentions a lawyer, lawsuit, regulator action, or a named law (FCRA, FCBA, TILA…) |

External check: CFPB's own `tags` column marks "Older American" and "Servicemember". Your `vulnerable_customer` flag should cover most of those.
