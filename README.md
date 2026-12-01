# Outpatient Referral Tracker

I built this project around a simple question for a fictional outpatient clinic. Which referrals are ready to schedule, and which still need follow-up?

The API uses Python, FastAPI, and SQLite. It assigns each new referral a status based on whether a reason was provided, and it rejects duplicate IDs without changing the original record. The app starts with three synthetic referrals, and new entries stay in the queue after a restart.

## Run it locally

From the project folder, run these commands in PowerShell with Python 3.12 installed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

1. Open Swagger UI. Under `POST /referrals`, select **Try it out** and submit a synthetic referral with a fresh ID, such as `DEMO-004`, and a reason. [Open Swagger UI](http://127.0.0.1:8000/docs)
2. Submit another referral with a different ID and leave out `reason`. Use `GET /referrals` to see the two records under `ready_to_schedule` and `needs_information`.

The local database is `data/referrals.sqlite3`. Set `REFERRAL_DB_PATH` to try the demo with a different file.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the intake rules and acceptance cases, see the [workflow specification](docs/referral-workflow.md).
