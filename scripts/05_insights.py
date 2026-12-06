"""
Complaint Radar - Step 5: business insights from the v3 classifications.

Run from the repo root (no API calls, free):
    uv run python scripts/05_insights.py

Writes reports/insights.md plus charts in reports/:
1. Does AI severity predict a real outcome (monetary relief)?  -> severity_vs_outcome
2. Which root causes end in money back?                       -> root_cause_outcome.png
3. Early warning: root causes whose monthly SHARE jumps >=50% vs the previous 3 months
   (shares, not counts, because narrative publication fell in 2026)  -> spikes
4. Independent check on all 61,951 complaints (no AI): templated / law-citing complaints
   by month -> templated_by_month.png
5. India context from the RBI Ombudsman Annual Report 2024-25.
"""

import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = pathlib.Path(".")
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)
PRED = ROOT / "data/preds/v3_sample_0-5000.parquet"
SAMPLE = ROOT / "data/raw/complaints_sample_5000.parquet"
FULL = ROOT / "data/raw/complaints_full.parquet"
MONEY = "Closed with monetary relief"

# RBI, Annual Report of Ombudsman Scheme 2024-25 (published 1 Dec 2025),
# https://rbi.org.in/Scripts/PublicationsView.aspx?id=23441  (Appendix 1.5 and cost section)
RBI = {
    "rbios_total_complaints": 1_334_244,
    "orbio_complaints": 296_321,
    "orbio_credit_card_complaints": 50_811,
    "credit_card_yoy_growth_pct": 20.04,
    "orbio_cost_per_complaint_inr": 1_582,
}


def pct(x):
    return round(100 * x, 1)


def main():
    p = pd.read_parquet(PRED)
    t = pd.read_parquet(SAMPLE)
    m = p.merge(t, on="complaint_id", suffixes=("_ai", ""))
    m["money"] = m["company_response_to_consumer"].eq(MONEY)
    m["month"] = pd.to_datetime(m["date_received"]).dt.to_period("M")
    out = ["# Complaint Radar - insights (prompt v3, 5,000-complaint sample)", ""]

    # 1. Severity vs outcome
    sev = m.groupby("severity").agg(n=("money", "size"), money_back=("money", "mean"))
    auc = roc_auc_score(m["money"], m["severity"])
    out += ["## 1. Does AI severity predict monetary relief?", "",
            "| Severity | Complaints | Closed with monetary relief |", "|---|---|---|"]
    out += [f"| {s} | {int(r.n)} | {pct(r.money_back)}% |" for s, r in sev.iterrows()]
    out += ["", f"AUC (severity -> monetary relief): **{auc:.2f}** (0.5 = no better than chance).",
            "Severity measures urgency of harm, not whether the harm is refundable, so it should not be "
            "used to predict payouts.", ""]

    # 2. Root cause vs outcome
    rc = m.groupby("root_cause")["money"].agg(["size", "mean"]).sort_values("mean")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(rc.index, rc["mean"] * 100, color="#3b6ea5")
    for i, (n, v) in enumerate(zip(rc["size"], rc["mean"])):
        ax.text(v * 100 + 0.4, i, f"{v * 100:.1f}%  (n={n})", va="center", fontsize=8)
    ax.set_xlabel("% closed with monetary relief")
    ax.set_title("Money back by AI-assigned root cause (5,000 CFPB credit-card complaints)")
    ax.set_xlim(0, rc["mean"].max() * 100 + 12)
    fig.tight_layout(); fig.savefig(REPORTS / "root_cause_outcome.png", dpi=160); plt.close(fig)
    out += ["## 2. Root cause predicts outcome", "",
            f"Money-back rate ranges from {pct(rc['mean'].max())}% ({rc.index[-1]}) to "
            f"{pct(rc['mean'].min())}% ({rc.index[0]}).", "", "![root cause outcome](root_cause_outcome.png)", ""]

    # 3. Spikes in monthly share
    ct = pd.crosstab(m["month"], m["root_cause"])
    share = ct.div(ct.sum(axis=1), axis=0)
    base = share.rolling(3).mean().shift(1)
    rows = []
    for c in ct.columns:
        for mo in ct.index[3:]:
            n, s, b = ct.loc[mo, c], share.loc[mo, c], base.loc[mo, c]
            if n >= 12 and b > 0 and s / b >= 1.5:
                rows.append((str(mo), c, int(n), pct(s), pct(b), round(s / b, 2)))
    spikes = pd.DataFrame(rows, columns=["month", "root_cause", "n", "share_pct", "prev3_avg_pct", "ratio"]) \
        .sort_values("ratio", ascending=False)
    spikes.to_csv(REPORTS / "spikes.csv", index=False)
    out += ["## 3. Early warnings: root-cause share up >=50% vs previous 3 months (min 12 complaints)", "",
            "| Month | Root cause | Complaints | Share | Prev. 3-month avg | Ratio |", "|---|---|---|---|---|---|"]
    out += [f"| {r.month} | {r.root_cause} | {r.n} | {r.share_pct}% | {r.prev3_avg_pct}% | {r.ratio}x |"
            for r in spikes.itertuples()]
    out += [""]

    # 4. Independent check on the full dataset (no AI)
    f = pd.read_parquet(FULL)
    f["month"] = pd.to_datetime(f["date_received"]).dt.to_period("M")
    txt = f["consumer_complaint_narrative"].fillna("")
    f["cites_usc"] = txt.str.contains(r"15\s*U\.?\s*S\.?\s*C|USC\s*1666|USC\s*1681|1681s-2|1666b", case=False, regex=True)
    key = (txt.str.lower().str.replace(r"x{2,}|\d|[^a-z ]", " ", regex=True)
           .str.replace(r"\s+", " ", regex=True).str.strip().str[:160])
    f["templated"] = key.map(key.value_counts()).ge(5) & key.str.len().gt(60)
    by = f.groupby("month").agg(n=("templated", "size"), cites_usc=("cites_usc", "mean"), templated=("templated", "mean"))
    by.to_csv(REPORTS / "templated_by_month.csv")
    fig, ax = plt.subplots(figsize=(9, 4))
    x = by.index.astype(str)
    ax.plot(x, by["cites_usc"] * 100, marker="o", label="cites US Code by section")
    ax.plot(x, by["templated"] * 100, marker="o", label="templated text (same opening in >=5 complaints)")
    ax.set_ylabel("% of month's complaints"); ax.legend(fontsize=8)
    ax.set_title(f"Templated credit-reporting wave, all {len(f):,} CFPB credit-card complaints with narratives")
    plt.setp(ax.get_xticklabels(), rotation=60, ha="right", fontsize=7)
    fig.tight_layout(); fig.savefig(REPORTS / "templated_by_month.png", dpi=160); plt.close(fig)
    mt = f.loc[f["templated"], "company_response_to_consumer"].eq(MONEY).mean()
    mn = f.loc[~f["templated"], "company_response_to_consumer"].eq(MONEY).mean()
    peak = by["templated"].idxmax()
    out += ["## 4. Independent check (no AI): a templated complaint wave", "",
            f"Across all {len(f):,} complaints, templated text peaked at {pct(by.loc[peak, 'templated'])}% in {peak} "
            f"and law-citing complaints at {pct(by['cites_usc'].max())}% in {by['cites_usc'].idxmax()} "
            f"(baseline about 4-5%). Templated complaints ended in monetary relief {pct(mt)}% of the time vs "
            f"{pct(mn)}% for the rest.", "",
            "Interpretation (inference, not proven by the data): the wording suggests third-party "
            "credit-repair filing. A triage rule that detects templates and routes them to a separate "
            "queue would free reviewers for genuine harm.", "",
            "![templated by month](templated_by_month.png)", ""]

    # 5. India context
    out += ["## 5. India context (RBI Ombudsman Annual Report 2024-25)", "",
            "| Metric | Value |", "|---|---|",
            f"| Complaints under RB-IOS, FY 2024-25 | {RBI['rbios_total_complaints']:,} |",
            f"| Credit-card complaints at the Ombudsman offices | {RBI['orbio_credit_card_complaints']:,} "
            f"({pct(RBI['orbio_credit_card_complaints'] / RBI['orbio_complaints'])}% of {RBI['orbio_complaints']:,}) |",
            f"| Growth in credit-card complaints, year on year | {RBI['credit_card_yoy_growth_pct']}% |",
            f"| RBI's cost of handling one complaint at an Ombudsman office | Rs {RBI['orbio_cost_per_complaint_inr']:,} |",
            "", "RBI publishes credit-card complaints as one product category. A root-cause layer like this "
            "one shows what sits inside that bucket.", "",
            "Source: https://rbi.org.in/Scripts/PublicationsView.aspx?id=23441", ""]

    (REPORTS / "insights.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
