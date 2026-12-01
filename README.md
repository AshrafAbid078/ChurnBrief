<p align="center">
  <img src="apps/web/public/brand/churnbrief-mark.png" alt="ChurnBrief logo" width="54" />
</p>

<h1 align="center">ChurnBrief</h1>

<p align="center"><strong>See who might leave and plan your next move.</strong></p>

<p align="center">
  Score customer data, understand predicted churn risk, and compare retention plans before approving outreach.
</p>

<p align="center">
  <a href="https://churn-brief-eight.vercel.app/"><strong>Open live demo</strong></a> ·
  <a href="https://churn-brief-eight.vercel.app/documentation">Documentation</a> ·
  <a href="#run-locally-on-windows">Quick start</a> ·
  <a href="#churn-prediction-model">Model</a> ·
  <a href="https://github.com/AshrafAbid078/ChurnBrief/blob/c461d91431f10b3ef0e693a2f90b2980021f2b2c/docs/DEPLOYMENT.md">Deployment</a>
</p>

<p align="center">
  <img alt="Next.js 16" src="https://img.shields.io/badge/Next.js_16-213245?style=flat&amp;logo=nextdotjs&amp;logoColor=ffffff" height="24" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-213245?style=flat&amp;logo=typescript&amp;logoColor=87beff" height="24" />
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python_3.12-213245?style=flat&amp;logo=python&amp;logoColor=ffd36d" height="24" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-213245?style=flat&amp;logo=fastapi&amp;logoColor=68e1c0" height="24" />
  <img alt="PostgreSQL 16" src="https://img.shields.io/badge/PostgreSQL_16-213245?style=flat&amp;logo=postgresql&amp;logoColor=9cc9ff" height="24" />
  <img alt="CatBoost" src="https://img.shields.io/badge/CatBoost-213245?style=flat" height="24" />
</p>

## Explore the live site

| Page | What you can do | Access |
| --- | --- | --- |
| [Homepage](https://churn-brief-eight.vercel.app/) | See a risk snapshot for the 7,043-customer IBM Telco benchmark and learn how the workflow fits together. | Public |
| [Documentation](https://churn-brief-eight.vercel.app/documentation) | Walk through CSV import, dashboard metrics, customer explanations, campaign approval, and pilot follow-up. | Public |
| [Feedback](https://churn-brief-eight.vercel.app/#feedback) | Submit a question, issue, or suggestion to the manager inbox. | Public |
| [Workspace](https://churn-brief-eight.vercel.app/dashboard) | Open scored batches, investigate customers, and work with retention campaigns. | [Workspace sign-in](https://churn-brief-eight.vercel.app/login) |

The site includes light and dark themes and a mobile navigation menu. After inactivity, the hosted API can take about a minute to wake on Render Free. Use only public benchmark data for uploads to the hosted demo. [Render Free limits](https://render.com/docs/free)

## Workspace features

| Area | What it does |
| --- | --- |
| **Batches** | Preview CSV column mappings and sample rows, review validation errors, and track background scoring. Each batch retains its scoring model version. |
| **Dashboard** | Review churn probability, the risk distribution, high-risk customers, and annualized revenue exposure for a scored batch. |
| **Customer Risk Explorer** | Find customers by ID, filter by risk, contract, and tenure, and see the features that raised or lowered the model score with SHAP. |
| **Segments** | Compare customer groups by contract, tenure, and risk. Open the matching customers or use a segment to start a campaign draft. |
| **Campaigns** | Preview assignments within a budget, duplicate and compare plans, and send a selected plan for approval. Download the frozen assignments as CSV or share a one-page PDF after approval. |
| **Pilot outcomes** | Assign treatment and holdout groups, record outreach and follow-up churn, and compare observed outcomes. |
| **Model Info** | Review held-out performance, calibration, and global feature importance. |

An **Analyst** uploads batches, investigates risks, drafts campaigns, and records pilot outcomes. A **Manager** reviews results, returns plans with feedback or approves them, and accesses the feedback inbox.

## Technology stack

| Layer | Technologies and responsibilities |
| --- | --- |
| Frontend | Next.js 16 App Router, React 19, and TypeScript 5. Tailwind CSS 4 styles the interface, TanStack Query manages API state and polling, and Recharts renders the dashboard and model charts. |
| API | Python 3.12, FastAPI, Uvicorn, and Pydantic 2. OpenAPI defines the HTTP contract, and `openapi-typescript` generates the frontend types. |
| Persistence | PostgreSQL 16 stores users, sessions, batches, predictions, campaigns, and feedback. SQLAlchemy 2 uses the psycopg 3 driver, and Alembic manages migrations. |
| Background jobs | Celery handles batch scoring and large campaign previews. Redis brokers tasks and supports rate limits. Celery Beat schedules recovery of queued jobs and expired claims. |
| Authentication | Argon2 hashes passwords. Server-side sessions use `HttpOnly` cookies, CSRF checks protect writes, and API permissions enforce Analyst and Manager access. |
| Data and ML | pandas and NumPy prepare data, scikit-learn provides baselines, calibration, and evaluation, CatBoost handles scoring and SHAP values, joblib serializes Python artifacts, and MLflow tracks training runs. |
| Testing and tooling | `pnpm` and `uv` install locked dependencies. ESLint, TypeScript, and Ruff check code. pytest and Hypothesis cover Python behavior. Playwright covers browser workflows. GitHub Actions runs CI on Windows with Node.js 20 and Python 3.12. |
| Hosted infrastructure | Vercel Hobby serves the frontend on Node.js 24. Two Render Free services run the API and Celery jobs on Python 3.12. Render Key Value provides the Redis-compatible broker, and Neon Free hosts PostgreSQL. |

## Churn prediction model

**CatBoost** is the deployed model. It uses gradient-boosted decision trees to rank customers by churn risk, then applies sigmoid calibration to the raw scores to produce churn probabilities.

### Training and evaluation

| Aspect | Implementation |
| --- | --- |
| Dataset | IBM Telco Customer Churn, a single snapshot of 7,043 customer records. |
| Features | 19 source fields cover areas such as contract, tenure, services, and billing. Three derived inputs add service count, automatic payment, and charges per tenure month. Customer IDs and churn labels are excluded from the 22 model inputs. |
| Model selection | Repeated stratified cross-validation compared a Dummy baseline, Logistic Regression, and CatBoost on the development split. CatBoost recorded **0.6719** mean PR-AUC against **0.6612** for Logistic Regression. |
| Calibration | Out-of-fold scores from the development data were used to compare sigmoid and isotonic calibration. The selected bundle uses sigmoid calibration. |
| Evaluation protocol | A stratified 80/20 split reserved 20% of the data for one held-out evaluation after model selection and calibration. |
| Explainability | CatBoost SHAP values show how each feature raised or lowered the raw score for a customer. Contract type, tenure, and internet service had the highest mean absolute SHAP values on the development data. |

### Held-out results

| Metric | Calibrated CatBoost | Interpretation |
| --- | ---: | --- |
| ROC-AUC | 0.84641 | How well scores rank churners above non-churners. |
| PR-AUC (average precision) | 0.66460 | How well precision holds up as more churners are identified. |
| Brier score | 0.13489 | Mean squared error of predicted probabilities. Lower is better. |
| Log-loss | 0.41398 | Probability error that penalizes confident mistakes. Lower is better. |
| Expected calibration error (10 bins) | 0.01685 | Average absolute gap between predicted and observed churn rates, weighted by bin size. |
| Top-decile lift | 2.859× | The highest-risk 10% had about 2.86 times the overall churn rate. |
| Recall in the highest-risk 20% | 51.34% | Share of actual churners found in the highest-scored fifth of the test set. |

These results describe the IBM Telco holdout. The dataset has no timestamps, and the random split evaluates performance within that snapshot. [Full model report](docs/model-report.md)

### Serving and interpreting results

The API and Celery worker verify the model bundle and feature schema before use. Each upload pins its model version so customer explanations use the model that produced the score. By default, the dashboard groups predicted probabilities into low risk (below 25%), medium risk (25% to under 50%), and high risk (50% and above). The Model Info page shows evaluation metrics, calibration, and global feature importance.

- **Predicted** values come from the model. SHAP contributions explain changes in the raw model score on the log-odds scale.
- **Assumed, not measured** labels editable planning inputs such as save rates, costs, and margins.
- **Calculated scenario** results combine predictions with those inputs. Treatment and holdout follow-up provides the observed outcomes used to evaluate a pilot.

## Architecture

```mermaid
flowchart LR
    Browser --> Web["Next.js on Vercel"]
    Web --> API["FastAPI on Render"]
    API --> DB["PostgreSQL on Neon"]
    API --> Queue["Redis-compatible queue"]
    Beat["Celery Beat"] --> Queue
    Queue --> Worker["Celery worker on Render"]
    Worker --> DB
```

The frontend forwards API requests through the same origin on Vercel for session cookies and CSRF protection. The hosted deployment configuration lives on `deploy/render-smoke`. [System architecture](docs/system-arch.md)

## Run locally on Windows

Use PowerShell from the repository root. The documented local stack uses Python 3.12, `uv`, Node.js 20, pnpm 12.16.1, PostgreSQL 16, and Redis 7.

### 1. Install dependencies

```powershell
python --version
uv sync --project ml --python 3.12 --locked
uv sync --project apps/api --python 3.12 --locked
pnpm --dir apps/web install --frozen-lockfile
```

Use a Python 3.12 interpreter for the `python scripts/run.py` commands below.

### 2. Start the database and queue

Start the PostgreSQL 16 Windows service, then create the application role and database. Adjust the bin path to match your installation. [PostgreSQL Windows installers](https://www.postgresql.org/download/windows/)

```powershell
$churnBriefPostgresBin = 'C:\Program Files\PostgreSQL\16\bin'
& "$churnBriefPostgresBin\createuser.exe" -h 127.0.0.1 -U postgres --pwprompt churnbrief
& "$churnBriefPostgresBin\createdb.exe" -h 127.0.0.1 -U postgres --owner=churnbrief churnbrief
```

Use a Redis 7.4 Windows build. Verify the ZIP's SHA-256 against the release before extracting it, then run this command in the extracted directory. [Redis Windows release](https://github.com/redis-windows/redis-windows/releases/tag/7.4.11)

```powershell
.\redis-server.exe --bind 127.0.0.1 --protected-mode yes --port 6379
```

In a second PowerShell window in that directory, run `.\redis-cli.exe -h 127.0.0.1 ping` and check for `PONG`.

### 3. Configure the environment and prepare the model

On first setup, copy [`.env.example`](.env.example) to `.env` with `Copy-Item .env.example .env`. Set the local database password, session secrets, and both demo passwords.

| Variable | Local value |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://churnbrief:<url-encoded-password>@127.0.0.1:5432/churnbrief` |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` |
| `WEB_ORIGIN` | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` |
| `MLFLOW_TRACKING_URI` | `http://127.0.0.1:5000` |

Keep the same browser-facing hostname for the web and API URLs so the session and CSRF cookies work across ports. Set `SECRET_KEY`, `CSRF_SECRET`, `DEMO_ANALYST_PASSWORD`, and `DEMO_MANAGER_PASSWORD` in the same file.

Review the dataset license, then place the classic CSV at `ml/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv`. Git ignores this file and the trained model artifacts. [IBM Telco Customer Churn dataset](https://www.kaggle.com/datasets/blastchar/telco-customer-churn)

For a fresh model build, start MLflow from the repository root in a separate PowerShell window before running bootstrap.

```powershell
New-Item -ItemType Directory -Path mlruns -Force | Out-Null
uv run --project ml --python 3.12 mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlruns/mlflow.db --artifacts-destination ./mlruns/artifacts
```

### 4. Start the workspace

```powershell
python scripts/run.py bootstrap
python scripts/run.py load-demo
python scripts/run.py up
```

Bootstrap prepares and promotes the model, applies migrations, and seeds workspace users and campaign actions. The optional `load-demo` command scores the benchmark so the dashboard has a completed batch on first sign-in.

Open [the local website](http://localhost:3000) and sign in as `analyst@churnbrief.local` or `manager@churnbrief.local` with the password set in `.env`. The API exposes [interactive API documentation](http://localhost:8000/docs) and a [readiness check](http://localhost:8000/ready). The stack logs are in `.pids/`, with startup details in `.pids/supervisor.log`.

Run `python scripts/run.py down` to stop the web, API, worker, and scheduler. Manage PostgreSQL, Redis, and MLflow separately.

## Verification and benchmarks

```powershell
python scripts/run.py lint
python scripts/run.py test
pnpm --dir apps/web exec playwright install chromium
pnpm --dir apps/web test:e2e
```

Run the Playwright suite against the local stack. The suite exercises sign-in, batch scoring, dashboard navigation, and campaign workflows.

<details>
<summary>Local performance benchmark</summary>

Run from the repository root after bootstrap.

```powershell
uv run --no-sync --project apps/api python scripts/benchmark.py
```

Measured with the 7,043-row Telco benchmark on Windows 11 Pro, an AMD Ryzen 7 7700, 31.1 GiB RAM, and Python 3.12.10.

| Operation | Samples | p50 | p95 | Median throughput |
| --- | ---: | ---: | ---: | ---: |
| Calibrated prediction for one customer | 100 | 8.34 ms | 10.00 ms | — |
| Full SHAP explanation for one customer | 100 | 12.91 ms | 15.26 ms | — |
| Batch prediction and top five SHAP factors | 5 full passes | 953.77 ms | 1,109.86 ms | 7,384 rows/s |

The benchmark includes feature preparation and measures warmed inference with 1,000-row batch chunks. Separate local runs took **2.938 s** and **3.422 s** from CSV submission to completion through the full stack.

</details>

## Project documentation

| Reference | Contents |
| --- | --- |
| [Product design](docs/DESIGN.md) | Data contracts, model design, API, and campaign calculations |
| [System architecture](docs/system-arch.md) | Module boundaries, sessions, model lifecycle, and deployment |
| [Application flow](docs/APPLICATION_FLOW.md) | User workflows, permissions, and failure recovery |
| [Model report](docs/model-report.md) | Model comparison, calibration, held-out metrics, and feature importance |
| [Deployment guide](https://github.com/AshrafAbid078/ChurnBrief/blob/c461d91431f10b3ef0e693a2f90b2980021f2b2c/docs/DEPLOYMENT.md) | Vercel, Render, and Neon configuration, smoke tests, and database restore |
| [Roadmap](docs/ROADMAP.md) | Post-release features and implementation entry points |
| [Agent implementation map](AGENTS.md) | Repository guide, working rules, and handoffs |
