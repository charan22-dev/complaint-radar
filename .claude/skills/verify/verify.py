"""Prove Complaint Radar works end to end. Exits 1 if anything is wrong. Never calls the paid API."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
README = (ROOT / "README.md").read_text(encoding="utf-8")
failures = []


def expect(name, got, wanted):
    ok = got == wanted
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {got}" + ("" if ok else f" (expected {wanted})"))
    if not ok:
        failures.append(name)


# 1. Recalculate the published numbers from the committed data.
M = json.loads((ROOT / "app_data" / "metrics.json").read_text())
df = pd.read_csv(ROOT / "app_data" / "classified.csv")
holdout = df.iloc[1000:2000]
expect("rows", len(df), M["sample"])
expect("hold-out accuracy", round((holdout.issue_ai == holdout.issue_cfpb).mean() * 100, 1), M["issue_accuracy_holdout"]["v3"])
expect("hold-out baseline", round(holdout.issue_cfpb.value_counts(normalize=True).iloc[0] * 100, 1), M["baseline_majority_class"])
quoted = set(re.findall(r"against a ([\d.]+)% baseline|baseline: ([\d.]+)%", README))
expect("every baseline in the README", {a or b for a, b in quoted}, {str(M["baseline_majority_class"])})
MEMO = (ROOT / "MEMO.md").read_text(encoding="utf-8")
expect("baseline in the memo", re.findall(r"baseline (\d+)%", MEMO), [str(round(M["baseline_majority_class"]))])
volume = int(re.search(r"complaints per year \| ([\d,]+)", MEMO)[1].replace(",", ""))
expect("memo reviewer hours", f"{round(volume * 0.87 * 4 / 60, -2):,.0f} reviewer hours" in MEMO, True)
expect("memo model cost", f"${volume * 0.23 / 1000:.0f} a year" in MEMO, True)
for label in (f"**{M['issue_accuracy_holdout']['v3']}%** accuracy (baseline: {M['baseline_majority_class']}%)",
              f"${M['cost_per_1000_usd']} per 1,000 complaints", f"{M['complaints_total']:,} CFPB"):
    expect(f"README says '{label}'", label in README, True)
money = df.company_response_to_consumer.eq("Closed with monetary relief").groupby(df.root_cause).mean() * 100
expect("money back, fees", round(money["fees_interest"], 1), 30.7)
expect("money back, credit reporting", round(money["credit_reporting"], 1), 3.1)
expect("legal-threat share", round(df.legal_threat.mean() * 100, 1), 26.8)

# 2. Open the real app with a stand-in for Claude, so triage runs without a paid call.
CALM = {"issue": "Closing your account", "root_cause": "service_failure", "severity": 2, "fraud": False, "discrimination": False,
        "vulnerable_customer": False, "legal_threat": False, "route_to": "general_service", "confidence": "high", "summary": "Test."}
answer = {}


class FakeClaude:
    def __init__(self, **_):
        self.messages = self

    def create(self, **_):
        usage = SimpleNamespace(input_tokens=1, output_tokens=1)
        return SimpleNamespace(stop_reason="end_turn", usage=usage, content=[SimpleNamespace(type="text", text=json.dumps(answer))])


anthropic.Anthropic = FakeClaude


def triage(text, **changes):
    answer.clear()
    answer.update({**CALM, **changes})
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
    app.secrets["ANTHROPIC_API_KEY"] = "not-a-real-key"
    app.run()
    app.text_area[0].set_value(text).run()
    app.button[0].click().run()
    return app


app = triage("My address was wrong.")
expect("app crashes", len(app.exception), 0)
expect("sent to a person first (default policy)", app.sidebar.metric[0].value, "13%")
expect("calm complaint is auto-routed", [bool(app.success), bool(app.warning)], [True, False])
for reason, change in {"severity 5": {"severity": 5}, "low confidence": {"confidence": "low"},
                       "discrimination": {"discrimination": True}, "vulnerable customer": {"vulnerable_customer": True}}.items():
    app = triage(f"Test complaint about {reason}.", **change)
    shown = " ".join(w.value for w in app.warning)
    expect(f"{reason} goes to a person", [bool(re.search("Send to a person first", shown)), reason in shown], [True, True])

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'VERIFIED: all checks passed'}")
sys.exit(bool(failures))
