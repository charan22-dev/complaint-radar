---
name: verify
description: Prove Complaint Radar works end to end. Use after any change to the app, data, prompts or published numbers, and before saying a task is done.
---

From the project folder, run:

    uv run --isolated --no-project --python 3.12 --with-requirements requirements.txt python .claude/skills/verify/verify.py

It recalculates the main published numbers from the committed data, then opens the real app and triages five test complaints with a stand-in for Claude, so it makes no paid API call.

Then try to break what you changed, and turn anything that breaks into a check in verify.py.

Not covered: the quality of real AI answers (scripts/04_evaluate.py does that), the gold-set numbers, and the look of the charts.

Report the last line of the output, what you tried to break, and what you could not check.
