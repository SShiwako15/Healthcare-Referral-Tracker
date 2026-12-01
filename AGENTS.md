# Outpatient Referral Tracker

This repository is a portfolio project about administrative referral intake and scheduling at a fictional outpatient clinic. Use synthetic records and keep scheduling rules administrative.

## Working in this repository

- Read `docs/referral-workflow.md` for requirements, status rules, and acceptance cases. Treat the current-state workflow as a fictional scenario.
- Use FastAPI, Python, and standard-library SQLite for the planned persistence milestone. Keep `data/referrals.json` as the synthetic seed fixture.
- Make changes in the milestone requested. Preserve existing API behavior unless the specification changes it.
- Run `python -m unittest discover -s tests -v` with the project virtual environment and report the actual result.
- When workflow behavior changes, update the relevant specification and cover the new behavior with an acceptance test. Use temporary databases for write tests.
