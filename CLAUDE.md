# Complaint Radar

AI triage for credit-card complaints, live at complaint-radar-charan.streamlit.app. README.md has the results and method.

- Keep the code plain enough to explain line by line, and explain what changed and why in a few sentences.
- Run the `verify` skill after any change to the app, data, prompts or published numbers. Don't say something works until it prints VERIFIED.
- Accuracy is measured on hold-out rows 1000-2000. Its baseline must come from the same rows. Never read those complaints to improve a prompt.
- Prompts are versioned. Add v4.txt; never edit v1 to v3.
- Headline numbers are typed into scripts/06_build_app_data.py. If a result changes, update them there, in app_data/metrics.json and in README.md.
- Keep the call and length limits in streamlit_app.py. The app is public and each triage costs money.
- Never commit .env or the raw narratives. Ask before pushing (it redeploys the live app) or making a paid API call.
