# Behavioral Fraud Intelligence V3.1 — Team War Lords

A Streamlit proof of concept for behavioural transaction monitoring, explainable hybrid risk scoring, transaction-burst analysis, relationship-network exploration, synthetic model evaluation, and human-led case review.

> **Important:** This is a synthetic-data proof of concept. The risk score is an investigation-priority index, not a probability of fraud. It does not connect to a bank, move money, or automatically block transactions. Analyst review remains necessary.

## Features

- Seven application workspaces: Overview, Transactions & simulation, Investigation, Network intelligence, Transaction burst analysis, Model evaluation, and Case management.
- Historical-median comparisons, weighted risk signals, and explicit escalation rules.
- Burst analysis accepts different transaction amounts, timestamps within a 60-minute window, and multiple beneficiaries.
- SQLite persistence for cases and analyst reviews.
- Downloadable investigation JSON, burst-analysis JSON, and case CSV.
- Dark navy presentation theme; the fraud engine and application workflows are retained from the supplied source.

## Run locally (Windows PowerShell)

Open this `fraud_poc` folder in VS Code. Python 3.12 is recommended for broad package-wheel compatibility. Python 3.14.3 may work if compatible wheels are available for every dependency; it was not verified as part of this package build.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local address printed by Streamlit (normally `http://localhost:8501`). To stop the server, press `Ctrl+C` in the terminal.

If `python` does not resolve, install Python 3.12 and reopen the terminal. Do not copy a `.venv` folder between computers; create it on the machine where the project runs.

## Deploy on Streamlit Community Cloud

1. Create a GitHub repository and upload the **contents of this `fraud_poc` folder** (so `app.py` and `requirements.txt` are at the repository root).
2. Confirm `.streamlit/config.toml` is included. Do not upload `.venv`, database files, secrets, or local cache files.
3. In Streamlit Community Cloud, choose **Create app**, select the repository and branch, and set the main file path to `app.py`.
4. Deploy. Streamlit installs the packages listed in `requirements.txt`.
5. Test every tab using the synthetic scenarios and run the case-review workflow.

### Database and deployment note

The application stores case and review records in a local SQLite file (`fraud_v3.db` by default). On hosted ephemeral filesystems, data may be lost when the app is restarted or redeployed. This is acceptable for a demo/POC, but **not production persistence**. For production, move persistence to a managed database and add authentication, authorization, secrets management, audit retention, monitoring, and security review before using real financial data.

You can override the database path with the `FRAUD_DB` environment variable. For example, in PowerShell:

```powershell
$env:FRAUD_DB = "fraud_v3.db"
```

## Risk policy (existing engine)

Base = 25% ML anomaly + 20% amount + 15% frequency + 20% context + 20% network. Final score = maximum of the weighted base score and any applicable rule floor. Levels: Low <35, Medium 35–<70, High 70–<90, Critical >=90. Rules are illustrative POC policy thresholds, not calibrated bank thresholds.

The burst-analysis workspace compares a set of individual transactions with manually supplied historical hourly count and total baselines. The single frequency value in the transaction simulator is a count only; it does not provide the amounts of those transactions.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The supplied suite contains 13 unit/regression tests. The model-evaluation tab uses a deterministic synthetic holdout; its metrics are not evidence of real-world or production performance.
