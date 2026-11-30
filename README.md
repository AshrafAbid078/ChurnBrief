# ChurnBrief

AI customer-retention decision platform. It estimates which customers are likely to churn, explains why, and helps plan budget-constrained retention campaigns.

> **Status:** v1 includes session sign-in, CSV uploads and background scoring, the risk dashboard and customer explanations, and campaign preview, approval, and CSV export.

## What ChurnBrief does
- **Predicts** churn probability with a calibrated model (Logistic Regression baseline, CatBoost candidate) and explains each score with SHAP.
- **Plans** retention campaigns under a budget using **assumed** save rates, margins and costs. These are scenario calculations.
- **Does not** prove that any retention action works. A churn model cannot show that a discount prevents churn. Real effectiveness needs treatment and outcome data from actual interventions.
- Uses the public IBM Telco benchmark: one snapshot of 7,043 customers, no timestamps, random train/test split. It shows no real temporal drift and no measured uplift.

## Releases
| Release | Contents |
|---|---|
| v1 | Auth with two roles, strict CSV upload, resilient batch scoring, risk dashboard, customer profile with SHAP, campaign planner with approval and export, model info page |
| v1.5 | What-if sensitivity tool, segmentation, CSV/PDF reports |
| v2 | ILP optimizer, simulated drift, synthetic uplift test harness (all labeled synthetic) |

## Windows setup

Use PowerShell with Python 3.12, `uv`, Node.js 20, and pnpm 12.16.1. Run these commands from the repository root to install from the lockfiles. If needed, set `$churnBriefPython` to the full path of a Python 3.12 interpreter.

```powershell
$churnBriefPython = 'python'
& $churnBriefPython --version
uv sync --project ml --python 3.12 --locked
uv sync --project apps/api --python 3.12 --locked
pnpm --dir apps/web install --frozen-lockfile
```

Install PostgreSQL 16 using the Windows installer. Start its Windows service and set `$churnBriefPostgresBin` to the installed `bin` directory. The commands below create the local database and its login and prompt for passwords. [PostgreSQL Windows installers](https://www.postgresql.org/download/windows/).

```powershell
$churnBriefPostgresBin = 'C:\Program Files\PostgreSQL\16\bin'
& "$churnBriefPostgresBin\createuser.exe" -h 127.0.0.1 -U postgres --pwprompt churnbrief
& "$churnBriefPostgresBin\createdb.exe" -h 127.0.0.1 -U postgres --owner=churnbrief churnbrief
& "$churnBriefPostgresBin\psql.exe" -h 127.0.0.1 -U churnbrief -d churnbrief -c 'SELECT 1'
```

For local development, extract a Redis 7.4 Windows ZIP from the community port and compare its SHA-256 hash with the release's published hash. Open PowerShell in the extracted directory and start Redis on loopback. [Redis 7.4 builds for Windows](https://github.com/redis-windows/redis-windows/releases/tag/7.4.11).

```powershell
.\redis-server.exe --bind 127.0.0.1 --protected-mode yes --port 6379
```

In another PowerShell window opened in the same directory, run `.\redis-cli.exe -h 127.0.0.1 ping` and check for `PONG`.

From the project root, run `Copy-Item .env.example .env` on the first setup and configure the local addresses.

| Variable | Local value |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://churnbrief:<password>@127.0.0.1:5432/churnbrief` with the password URL-encoded |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` |
| `MLFLOW_TRACKING_URI` | `http://127.0.0.1:5000` |
| `WEB_ORIGIN` | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` |

Set `SECRET_KEY`, `CSRF_SECRET`, and the demo user passwords in the same file.

Start MLflow from the project root in a separate PowerShell window before training or running a bootstrap that trains a model. Runs and artifacts are stored under the ignored `mlruns/` directory.

```powershell
New-Item -ItemType Directory -Path mlruns -Force | Out-Null
uv run --project ml --python 3.12 mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlruns/mlflow.db --artifacts-destination ./mlruns/artifacts
```

Check MLflow with `curl.exe -fsS http://127.0.0.1:5000/health`. It should return `OK`.

## Quick start

1. Check the dataset license, download the classic IBM Telco Customer Churn CSV, and place it at `ml/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv`. The file is git-ignored. [IBM Telco Customer Churn on Kaggle](https://www.kaggle.com/datasets/blastchar/telco-customer-churn).
2. Start PostgreSQL, Redis, and MLflow and configure `.env` as described above.
3. Run `& $churnBriefPython scripts/run.py bootstrap` from the repository root to prepare and promote the model, migrate the database, and seed demo users and actions.
4. Run `& $churnBriefPython scripts/run.py up` and open `http://localhost:3000`. The runner builds Next.js and starts the API, a solo Celery worker, a standalone beat scheduler, and the web app. Logs are in `.pids/`.
5. Run `& $churnBriefPython scripts/run.py down` to stop those four processes. Manage PostgreSQL, Redis, and MLflow separately.

Sign in as `analyst@churnbrief.local` to upload a CSV and build campaigns, or `manager@churnbrief.local` to approve campaigns. Set both passwords in `.env`. To populate the demo dashboard before uploading, run `& $churnBriefPython scripts/run.py load-demo` after bootstrap.

For local stack startup, use the same loopback hostname for `WEB_ORIGIN` and `NEXT_PUBLIC_API_URL` so the browser can share the session and CSRF cookies across ports. If startup fails, check `.pids/supervisor.log` and the service log it names. Manual reconciliation is available with `uv run --no-sync --project apps/api python scripts/reconcile_batches.py`.

## Documentation
| File | Purpose |
|---|---|
| `docs/DESIGN.md` | Data, ML spec, database schema, campaign math, API, screens |
| `docs/system-arch.md` | Components, module boundaries, model lifecycle, security, deployment |
| `docs/APPLICATION_FLOW.md` | User flows, state machines, error handling, acceptance checks |
| `docs/SPEC-ERRATA.md` | Historical decisions and change log (non-authoritative) |
| `docs/build-prompt.md` | Ordered implementation prompts |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Post-v1 priorities, agent prompt, and code entry points |
| `docs/AGENT-TOOLING.md` | Optional agent skills and tools, per-prompt mapping, safety rules |
| `AGENTS.md` | Rules for coding agents |

## Evidence labels used in the UI
Predicted (model output), Assumed (editable business inputs), Calculated (predictions combined with assumptions), Simulated (synthetic data, v2 only).

## Data and privacy
Use only the public benchmark data in any hosted demo. Do not upload real customer data.

## Performance benchmark

Run from the repository root after bootstrap.

```powershell
uv run --no-sync --project apps/api python scripts/benchmark.py
```

Measured on Windows 11 Pro, AMD Ryzen 7 7700 (8 cores, 16 threads), 31.1 GiB RAM, and Python 3.12.10. The CatBoost `v1` bundle scored the classic 7,043-row IBM Telco CSV.

| Operation | Samples | p50 | p95 | Median throughput |
|---|---:|---:|---:|---:|
| Calibrated prediction for one customer | 100 | 8.34 ms | 10.00 ms | |
| Full SHAP explanation for one customer | 100 | 12.91 ms | 15.26 ms | |
| Batch prediction and top five SHAP factors | 5 full passes | 953.77 ms | 1,109.86 ms | 7,384 rows/s |

The benchmark times the warmed inference functions, including feature preparation. Batch passes use 1,000-row chunks. It excludes HTTP, file validation, Redis, and PostgreSQL work. Separate live uploads took **2.938 s** and **3.422 s** from HTTP submission to completion with 7,043 pinned predictions through FastAPI, Celery, Redis 7.4.11, and PostgreSQL 16.16 on the same machine.

## Known limitations

- The benchmark dataset is one static snapshot of 7,043 customers. Evaluation uses a random split. Temporal performance, drift, and real retention effects remain unmeasured.
- Campaign results depend on editable save rates, margins, horizons, and costs. They are calculated scenarios.
- The local stack uses one solo Celery worker and a separate beat process. ChurnBrief exercises both on Windows. [Celery platform support](https://docs.celeryq.dev/en/stable/faq.html#does-celery-support-windows).
