"""
Complaint Radar - Step 4: score the classifier honestly.

Usage (from the repo root):
    uv run python scripts/04_evaluate.py --prompt v1                    # rows 0-1000
    uv run python scripts/04_evaluate.py --prompt v2 --range 1000-2000  # hold-out rows

Three independent checks, none of them written by Claude:
1. Issue vs the CFPB label the consumer chose      -> accuracy, macro F1, confusion matrix
2. vulnerable_customer flag vs CFPB's own tags      -> recall on "Older American" / "Servicemember"
3. Severity, root cause and flags vs YOUR gold set  -> agreement and Cohen's kappa

Writes reports/eval_<prompt>.md (paste-ready numbers), a confusion matrix CSV and PNG,
and reports/errors_<prompt>.csv (30 wrong answers to read for error analysis).
"""

import argparse
import json
import pathlib

import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, cohen_kappa_score, confusion_matrix, f1_score

ROOT = pathlib.Path(".")
SAMPLE = ROOT / "data/raw/complaints_sample_5000.parquet"
GOLD = ROOT / "data/labels/gold_100.xlsx"
REPORTS = ROOT / "reports"
FLAGS = ["fraud", "discrimination", "vulnerable_customer", "legal_threat"]


def short(s: str) -> str:
    return s if len(s) <= 28 else s[:26] + "…"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--range", default="0-1000", help="which sample rows, e.g. 0-1000 or 1000-2000")
    args = ap.parse_args()
    REPORTS.mkdir(exist_ok=True)

    truth = pd.read_parquet(SAMPLE)
    path = ROOT / "data/preds" / f"{args.prompt}_sample_{args.range}.parquet"
    legacy = ROOT / "data/preds" / f"{args.prompt}_sample.parquet"  # first v1 run, before ranges existed
    pred = pd.read_parquet(path if path.exists() else legacy)
    name = f"{args.prompt}_{args.range}"
    errors = int(pred["error"].notna().sum()) if "error" in pred else 0
    pred = pred[pred["error"].isna()] if "error" in pred else pred
    df = pred.merge(truth, on="complaint_id", suffixes=("_pred", ""))
    lines = [f"# Evaluation - prompt {args.prompt}, sample rows {args.range}", "",
             f"Complaints scored: {len(df):,} (API errors/refusals excluded: {errors})", ""]

    # 1. Issue vs CFPB label
    y, p = df["issue"], df["issue_pred"]
    acc, f1m, f1w = accuracy_score(y, p), f1_score(y, p, average="macro", zero_division=0), \
        f1_score(y, p, average="weighted", zero_division=0)
    top = y.value_counts().iloc[0] / len(y)
    lines += ["## 1. Issue vs the category the consumer chose (CFPB label)", "",
              "| Metric | Value |", "|---|---|",
              f"| Accuracy | {acc:.1%} |", f"| Macro F1 (every category counts equally) | {f1m:.3f} |",
              f"| Weighted F1 | {f1w:.3f} |",
              f"| Baseline: always guess the biggest category | {top:.1%} |", ""]
    rep = classification_report(y, p, zero_division=0, output_dict=True)
    lines += ["| Issue | Support | Precision | Recall | F1 |", "|---|---|---|---|---|"]
    for k, v in sorted(((k, v) for k, v in rep.items() if isinstance(v, dict) and k in set(y)),
                       key=lambda kv: -kv[1]["support"]):
        lines.append(f"| {k} | {int(v['support'])} | {v['precision']:.2f} | {v['recall']:.2f} | {v['f1-score']:.2f} |")
    labels = list(y.value_counts().index)
    cm = pd.DataFrame(confusion_matrix(y, p, labels=labels), index=labels, columns=labels)
    cm.to_csv(REPORTS / f"confusion_{name}.csv")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        norm = cm.div(cm.sum(axis=1).replace(0, 1), axis=0)
        fig, ax = plt.subplots(figsize=(11, 9))
        ax.imshow(norm.values, cmap="Blues", vmin=0, vmax=1)
        ax.set_xticks(range(len(labels)), [short(l) for l in labels], rotation=60, ha="right", fontsize=8)
        ax.set_yticks(range(len(labels)), [short(l) for l in labels], fontsize=8)
        for i in range(len(labels)):
            for j in range(len(labels)):
                if cm.values[i, j]:
                    ax.text(j, i, cm.values[i, j], ha="center", va="center", fontsize=7,
                            color="white" if norm.values[i, j] > 0.5 else "black")
        ax.set_xlabel("Predicted by Claude"); ax.set_ylabel("Chosen by consumer (CFPB)")
        ax.set_title(f"Issue confusion matrix - prompt {args.prompt} (row-normalised colour, counts shown)")
        fig.tight_layout(); fig.savefig(REPORTS / f"confusion_{name}.png", dpi=160); plt.close(fig)
        lines += ["", f"![confusion matrix](confusion_{name}.png)", ""]
    except ImportError:
        lines += ["", "(install matplotlib for the confusion-matrix image)", ""]

    # 2. vulnerable_customer vs CFPB tags
    tagged = df["tags"].fillna("").str.contains("Older American|Servicemember")
    rec = df.loc[tagged, "vulnerable_customer"].mean() if tagged.any() else float("nan")
    fp = df.loc[~tagged, "vulnerable_customer"].mean()
    # Tags come from the consumer's profile. Only complaints whose TEXT reveals age or service can be caught.
    said = df["consumer_complaint_narrative"].str.contains(
        r"\b(?:veteran|military|army|navy|air force|marines?|servicemember|deployed|active duty|retired|retiree|"
        r"senior|elderly|years old|[6-9]\d[- ]year[- ]old|disab\w*|fixed income|cancer|hospital\w*)\b", case=False, regex=True)
    det = tagged & said
    rec_det = df.loc[det, "vulnerable_customer"].mean() if det.any() else float("nan")
    lines += ["## 2. vulnerable_customer flag vs CFPB's own tags", "",
              "| Metric | Value |", "|---|---|",
              f"| Tagged complaints (Older American / Servicemember) | {int(tagged.sum())} |",
              f"| Share of tagged complaints the flag catches (recall, all) | {rec:.1%} |",
              f"| Tagged complaints whose text mentions age/service/disability | {int(det.sum())} |",
              f"| Recall on those text-detectable complaints | {rec_det:.1%} |",
              f"| Flag rate on untagged complaints | {fp:.1%} |", "",
              "Note: tags come from the consumer's profile, not the text, so some tagged consumers never "
              "mention it - recall here is a lower bound.", ""]

    # 3. Gold set
    gold_pred_path = ROOT / "data/preds" / f"{args.prompt}_gold.parquet"
    if GOLD.exists() and gold_pred_path.exists():
        g = pd.read_excel(GOLD, sheet_name="label", dtype=str)
        g = g[g["severity"].notna() & g["root_cause"].notna()]
        gp = pd.read_parquet(gold_pred_path)
        m = g.merge(gp, on="complaint_id", suffixes=("_human", "_ai"))
        if len(m):
            sev_h, sev_a = m["severity_human"].astype(float).astype(int), m["severity_ai"].astype(int)
            lines += [f"## 3. Agreement with the hand-labelled gold set ({len(m)} complaints)", "",
                      "| Field | Exact agreement | Cohen's kappa |", "|---|---|---|",
                      f"| Severity | {(sev_h == sev_a).mean():.1%} (within ±1: {((sev_h - sev_a).abs() <= 1).mean():.1%}) "
                      f"| {cohen_kappa_score(sev_h, sev_a, weights='quadratic'):.2f} (quadratic-weighted) |",
                      f"| Root cause | {(m['root_cause_human'] == m['root_cause_ai']).mean():.1%} "
                      f"| {cohen_kappa_score(m['root_cause_human'], m['root_cause_ai']):.2f} |"]
            for f in FLAGS:
                h = m[f"{f}_human"].fillna("N").str.upper().eq("Y")
                a = m[f"{f}_ai"].astype(bool)
                k = cohen_kappa_score(h, a) if h.nunique() > 1 or a.nunique() > 1 else float("nan")
                lines.append(f"| {f} (human Y: {int(h.sum())}, AI Y: {int(a.sum())}) | {(h == a).mean():.1%} | {k:.2f} |")
            lines += ["", "Kappa guide: <0.2 slight, 0.2-0.4 fair, 0.4-0.6 moderate, 0.6-0.8 substantial, >0.8 near-perfect.", ""]
            dis = m[(sev_h - sev_a).abs() >= 2][["complaint_id", "severity_human", "severity_ai", "root_cause_human",
                                                  "root_cause_ai", "notes", "summary"]]
            dis.to_csv(REPORTS / f"gold_disagreements_{args.prompt}.csv", index=False)
    else:
        lines += ["## 3. Gold set", "", "Not scored yet: finish data/labels/gold_100.xlsx and run "
                  f"`scripts/03_classify.py --set gold --prompt {args.prompt}`.", ""]

    # 4. Cost and speed
    tok = {c: int(pred[c].fillna(0).sum()) for c in ["input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens"]}
    price = {"input_tokens": 0.10, "output_tokens": 0.50, "cache_write_tokens": 0.125, "cache_read_tokens": 0.01}
    usd = sum(tok[c] * price[c] / 1e6 for c in tok)
    lines += ["## 4. Cost and speed (measured from logged tokens)", "",
              "| Metric | Value |", "|---|---|",
              f"| Total cost | ${usd:.4f} |", f"| Cost per 1,000 complaints | ${usd / len(pred) * 1000:.3f} |",
              f"| Median latency per complaint | {pred['latency_s'].median():.1f}s |",
              f"| Tokens | {json.dumps(tok)} |", ""]

    # Error file for reading 30 mistakes
    wrong = df[df["issue"] != df["issue_pred"]]
    wrong.sample(min(30, len(wrong)), random_state=1)[
        ["complaint_id", "issue", "issue_pred", "root_cause", "confidence", "summary", "consumer_complaint_narrative"]
    ].to_csv(REPORTS / f"errors_{name}.csv", index=False)
    lines += ["## 5. Low-confidence share", "",
              f"{(pred['confidence'] == 'low').mean():.1%} of complaints marked low confidence; "
              f"accuracy on high-confidence ones: {accuracy_score(df.loc[df['confidence'] == 'high', 'issue'], df.loc[df['confidence'] == 'high', 'issue_pred']):.1%}", ""]

    (REPORTS / f"eval_{name}.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nWrote reports/eval_{name}.md, confusion_{name}.csv/.png, errors_{name}.csv")


if __name__ == "__main__":
    main()
