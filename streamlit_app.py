"""
Complaint Radar - Streamlit app.

Run locally:   uv run streamlit run streamlit_app.py
Deploy:        Streamlit Community Cloud, with ANTHROPIC_API_KEY in the app's Secrets.

Tab 1 Triage: paste a complaint -> structured triage record from Claude (prompt v3) + routing rule.
Tab 2 Radar:  trends, early warnings and evaluation from the 5,000-complaint run (precomputed).
"""

import importlib.util
import json
import os
import pathlib
import re
import time

import altair as alt
import pandas as pd
import streamlit as st

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "app_data"
PROMPT_VERSION = "v3"
MODEL = "claude-haiku-5-5"
MAX_CHARS = 4000          # protects the API budget on a public app
MAX_CALLS_PER_SESSION = 10

st.set_page_config(page_title="Complaint Radar", page_icon="📡", layout="wide")

# Reuse the exact schema and enums the evaluated pipeline used.
_spec = importlib.util.spec_from_file_location("classify", ROOT / "scripts" / "03_classify.py")
classify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(classify)
SYSTEM = (ROOT / "prompts" / f"{PROMPT_VERSION}.txt").read_text()


@st.cache_data
def load():
    df = pd.read_csv(DATA / "classified.csv", parse_dates=["date_received"])
    df["month"] = df["date_received"].dt.to_period("M").dt.to_timestamp()
    tm = pd.read_csv(DATA / "templated_by_month.csv")
    metrics = json.loads((DATA / "metrics.json").read_text())
    templates = json.loads((DATA / "templates.json").read_text())["templates"]
    return df, tm, metrics, templates


def normalise(text: str) -> str:
    t = re.sub(r"x{2,}|\d|[^a-z ]", " ", text.lower())
    return re.sub(r"\s+", " ", t).strip()[:160]


def api_key() -> str | None:
    """Streamlit Cloud: from the app's Secrets. Locally: from .env (git-ignored)."""
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env", override=True)
        except ImportError:
            pass
        return os.environ.get("ANTHROPIC_API_KEY")


@st.cache_data(show_spinner=False, max_entries=200)
def triage(text: str) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key())
    t0 = time.time()
    resp = client.messages.create(
        model=MODEL, max_tokens=2000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": f"Complaint:\n{text}"}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": classify.SCHEMA}},
    )
    if resp.stop_reason in ("refusal", "max_tokens"):
        return {"error": resp.stop_reason}
    rec = classify.normalise(json.loads(next(b.text for b in resp.content if b.type == "text")))
    u = resp.usage
    cost = (u.input_tokens * 0.10 + u.output_tokens * 0.50 + (getattr(u, "cache_read_input_tokens", 0) or 0) * 0.01
            + (getattr(u, "cache_creation_input_tokens", 0) or 0) * 0.125) / 1e6
    rec["_latency_s"] = round(time.time() - t0, 1)
    rec["_cost_usd"] = cost
    return rec


POLICIES = {
    "Balanced (default): severity 5, low confidence, discrimination or vulnerable customer": (5, ("discrimination", "vulnerable_customer")),
    "Cautious: severity 5, low confidence, or any risk flag": (5, ("discrimination", "vulnerable_customer", "legal_threat")),
    "Very cautious: severity 4+, low confidence, or any risk flag": (4, ("discrimination", "vulnerable_customer", "legal_threat")),
    "Lean: severity 5 or low confidence only": (5, ()),
}


def as_bool(v) -> bool:
    return v is True or str(v) == "True"


def needs_person(r: dict, policy: str) -> list[str]:
    min_sev, flags = POLICIES[policy]
    reasons = []
    if int(r["severity"]) >= min_sev:
        reasons.append(f"severity {r['severity']}")
    if r["confidence"] == "low":
        reasons.append("low confidence")
    for flag in flags:
        if as_bool(r.get(flag)):
            reasons.append(flag.replace("_", " "))
    return reasons


df, tm, M, TEMPLATES = load()

st.title("📡 Complaint Radar")
st.caption("AI triage for a credit-card complaints team, evaluated on real CFPB complaints. "
           f"Model: Claude Haiku 5.5 · prompt {PROMPT_VERSION} · "
           f"{M['issue_accuracy_holdout']['v3']}% issue accuracy on 1,000 held-out complaints · "
           f"${M['cost_per_1000_usd']:.2f} per 1,000 complaints")

policy = st.sidebar.radio("Human-review policy", list(POLICIES), index=0,
                          help="Which complaints a person must see before anything is automated.")
share_person = df.apply(lambda r: bool(needs_person(r.to_dict(), policy)), axis=1).mean() * 100
st.sidebar.metric("Complaints sent to a person first", f"{share_person:.0f}%")
st.sidebar.caption("Measured on the 5,000 classified CFPB complaints. Everything else is auto-routed to "
                   "the suggested queue; legal threats still route to compliance.")

tab_triage, tab_radar, tab_method = st.tabs(["🧭 Triage", "📈 Radar", "🔬 How it was tested"])

# ---------------------------------------------------------------- Triage
with tab_triage:
    examples = {
        "— pick an example or paste your own —": "",
        "Disputed charge denied": "I disputed a $640 charge from an online furniture store that never delivered. "
            "The bank closed my dispute after 2 weeks saying the merchant provided proof of delivery, but the "
            "tracking shows it went to a different city. I want the charge reversed.",
        "Card opened in my name": "Someone opened a store credit card in my name using my SSN and ran up $2,300. "
            "I filed a police report and an FTC identity theft report, but the bank keeps billing me and "
            "reported it to the credit bureaus. I'm 74 and live on social security.",
        "Rude service only": "I called three times to update my mailing address and every agent transferred me "
            "around. It's finally done but the experience was terrible.",
    }
    pick = st.selectbox("Example", list(examples))
    text = st.text_area("Complaint text", value=examples[pick], height=180, max_chars=MAX_CHARS,
                        placeholder="Paste a credit-card complaint…")
    calls = st.session_state.setdefault("calls", 0)
    go = st.button("Triage complaint", type="primary",
                   disabled=not text.strip() or calls >= MAX_CALLS_PER_SESSION)
    limit_note = st.empty()

    if go:
        if not api_key():
            st.error("No API key configured. Add ANTHROPIC_API_KEY to the app's secrets.")
        else:
            with st.spinner("Reading the complaint…"):
                try:
                    r = triage(text.strip())
                    st.session_state["calls"] = calls + 1
                except Exception as e:  # keep the public demo alive
                    r = {"error": type(e).__name__}
            if "error" in r:
                st.error(f"The model couldn't classify this one ({r['error']}). Try again or shorten it.")
            else:
                reasons = needs_person(r, policy)
                if reasons:
                    st.warning(f"**Send to a person first** — {', '.join(reasons)}. Suggested queue: **{r['route_to']}**")
                else:
                    st.success(f"**Auto-route to {r['route_to']}** — no high-risk signals")
                if normalise(text) in TEMPLATES:
                    st.info(f"🧾 **Templated filing**: this opening appears in {TEMPLATES[normalise(text)]:,} "
                            "CFPB complaints. Consider the templated-complaints queue.")
                c1, c2, c3 = st.columns(3)
                c1.metric("Severity", f"{r['severity']} / 5")
                c2.metric("Route to", r["route_to"].replace("_", " "))
                c3.metric("Confidence", r["confidence"])
                st.markdown(f"**Root cause:** {r['root_cause'].replace('_', ' ')}  \n"
                            f"**CFPB issue:** {r['issue']}  \n**Summary:** {r['summary']}")
                flags = [f.replace("_", " ") for f in ("fraud", "discrimination", "vulnerable_customer", "legal_threat") if r[f]]
                st.markdown("**Risk flags:** " + (", ".join(flags) if flags else "none"))
                st.caption(f"{r['_latency_s']}s · ${r['_cost_usd']:.5f} for this complaint")
                with st.expander("Raw JSON"):
                    st.json({k: v for k, v in r.items() if not k.startswith("_")})

    limit_note.caption(f"Demo limit: {MAX_CALLS_PER_SESSION - st.session_state['calls']} triages left in this "
                       f"session · max {MAX_CHARS:,} characters · don't paste real personal data.")

# ---------------------------------------------------------------- Radar
with tab_radar:
    st.subheader("Early warning: a templated complaint wave")
    st.caption(f"All {M['complaints_total']:,} CFPB credit-card complaints with narratives, Jan 2025 – Jul 2026. "
               "No AI involved: plain text matching. The AI's root-cause spike flagged the same months.")
    t2 = tm.rename(columns={"cites_usc": "Cites US Code by section", "templated": "Templated text"})
    t2[["Cites US Code by section", "Templated text"]] *= 100
    long = t2.melt(id_vars="month", value_vars=["Cites US Code by section", "Templated text"],
                   var_name="signal", value_name="pct")
    st.altair_chart(alt.Chart(long).mark_line(point=True).encode(
        x=alt.X("month:N", title=None), y=alt.Y("pct:Q", title="% of month's complaints"),
        color=alt.Color("signal:N", title=None)).properties(height=280), width="stretch")
    st.markdown("Templated complaints ended in **monetary relief 0.4%** of the time vs **17.0%** for the rest — "
                "a separate queue would free reviewers for genuine harm.")

    st.subheader("Root cause by month (AI, 5,000-complaint sample)")
    share = (df.groupby(["month", "root_cause"]).size() / df.groupby("month").size()).rename("share").reset_index()
    share["share"] *= 100
    st.altair_chart(alt.Chart(share).mark_area().encode(
        x=alt.X("month:T", title=None), y=alt.Y("share:Q", stack="normalize", title="Share of month"),
        color=alt.Color("root_cause:N", title="Root cause"), tooltip=["month:T", "root_cause", alt.Tooltip("share:Q", format=".1f")]
    ).properties(height=320), width="stretch")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Money back by root cause")
        rc = (df.assign(money=df["company_response_to_consumer"].eq("Closed with monetary relief"))
              .groupby("root_cause")["money"].mean().mul(100).round(1).sort_values(ascending=False).reset_index())
        st.altair_chart(alt.Chart(rc).mark_bar().encode(
            x=alt.X("money:Q", title="% closed with monetary relief"), y=alt.Y("root_cause:N", sort="-x", title=None),
            tooltip=["root_cause", "money"]).properties(height=300), width="stretch")
    with col2:
        st.subheader("Where the AI routes them")
        rt = df["route_to"].value_counts().rename_axis("queue").reset_index(name="complaints")
        st.altair_chart(alt.Chart(rt).mark_bar().encode(
            x=alt.X("complaints:Q"), y=alt.Y("queue:N", sort="-x", title=None)).properties(height=300),
            width="stretch")
        st.metric("Sent to a person first (current policy)", f"{share_person:.0f}%")

    st.subheader("Browse classified complaints")
    company = st.selectbox("Company", ["All"] + df["company"].value_counts().head(15).index.tolist())
    view = df if company == "All" else df[df["company"] == company]
    st.dataframe(view[["date_received", "company", "issue_cfpb", "issue_ai", "root_cause", "severity",
                       "route_to", "summary"]].sort_values("date_received", ascending=False).head(300),
                 width="stretch", hide_index=True)

# ---------------------------------------------------------------- Method
with tab_method:
    st.subheader("How it was tested")
    a = M["issue_accuracy_holdout"]
    st.markdown(f"""
**Data.** {M['complaints_total']:,} CFPB credit-card complaints with consumer narratives (Jan 2025 – Jul 2026). The CFPB
stopped publishing narratives in Aug 2026; they were rebuilt from its FOIA Reading Room archive and cross-checked
against the live bulk file (100% ID and label match).

**Check 1 — issue vs the category the consumer chose**, on 1,000 held-out complaints (none read when writing the prompts):

| Prompt | Accuracy | Macro F1 |
|---|---|---|
| v1 (my own category definitions) | {a['v1']}% | {M['macro_f1_holdout']['v1']} |
| v2 (definitions rebuilt from CFPB's sub-issue lists) | {a['v2']}% | {M['macro_f1_holdout']['v2']} |
| v3 (+ discrimination, vulnerable, severity calibration) | {a['v3']}% | {M['macro_f1_holdout']['v3']} |
| Baseline: always guess the largest category | {M['baseline_majority_class']}% | — |

v1 → v2: v2 right where v1 wrong on {M['v1_vs_v2_mcnemar']['v2_right_v1_wrong']} complaints, the reverse on
{M['v1_vs_v2_mcnemar']['v1_right_v2_wrong']} (McNemar p < 10⁻²¹; gain +{M['v1_vs_v2_mcnemar']['gain_pts']} pts,
95% CI {M['v1_vs_v2_mcnemar']['ci95'][0]}–{M['v1_vs_v2_mcnemar']['ci95'][1]}).

**Check 2 — hand-labelled gold set** ({M['gold_n']} complaints labelled against a written guide):
severity {M['gold_v3']['severity_exact']}% exact / {M['gold_v3']['severity_within_1']}% within ±1 (κ {M['gold_v3']['severity_kappa_qw']}),
root cause {M['gold_v3']['root_cause_agreement']}% (κ {M['gold_v3']['root_cause_kappa']}), fraud flag κ {M['gold_v3']['fraud_kappa']}.
Small sample, and v3 was written after seeing v2's gold-set errors, so treat these as indicative.

**Check 3 — real outcomes.** AI severity does *not* predict monetary relief (AUC 0.51): severity measures urgency,
not refundability. Root cause does (30.7% money back for fees vs 3.1% for credit reporting).

**Cost & speed.** ${M['cost_per_1000_usd']:.2f} per 1,000 complaints, {M['median_latency_s']}s median, Claude Haiku 5.5 with
structured outputs and prompt caching.

**Human in the loop.** The default policy sends severity 5, low-confidence, discrimination and vulnerable-customer
complaints to a person first (about 13% of complaints); the sidebar shows the trade-off for stricter policies.
Legal-threat flags are inflated by templated letters that cite laws by section (26.8% of complaints), so they route
to the compliance queue rather than jumping the line.

Code, prompts and every result file: [github.com/charan22-dev/complaint-radar](https://github.com/charan22-dev/complaint-radar)
""")
