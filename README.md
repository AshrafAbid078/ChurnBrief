# ChurnBrief

AI customer-retention decision platform. It estimates which customers are likely to churn, explains why, and helps plan budget-constrained retention campaigns.

> **Status:** M1 delivers sign-in, the read-only risk dashboard, customer explanations, and model evaluation on the demo batch. CSV uploads and background scoring are scheduled for M2. Campaigns are scheduled for M3.

## What it is (and is not)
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

Use PowerShell with Windows Python 3.12, `uv`, Node.js 20, and pnpm. On this PC, use the existing virtual environment to launch the task runner. On other PCs, use the path to a local Python 3.12 interpreter. Install API and ML dependencies into their ChurnBrief environments with `uv` when the scaffold is available.

```powershell
$churnBriefPython = 'F:\portfolio\backend\.venv\Scripts\python.exe'
& $churnBriefPython --version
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

From the project root, copy `.env.example` to `.env` and configure the local addresses.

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

For batch scoring, run one Celery worker with `--pool=solo` and one separate beat process (`python scripts/reconcile_batches.py` is also available for manual reconciliation). Verified in P9 on Windows (`AMD Ryzen 7 7700 8-Core Processor`, `31.1 GB RAM`, PostgreSQL 16, Redis 7.4.11, CatBoost `v1` bundle): end-to-end 7,043-row classic Telco upload scored cleanly under `--pool=solo` in `2.304 s` worker elapsed time (`3.155 s` HTTP upload-to-completed wall time), and standalone Celery beat recovered and completed an unclaimed stale batch. [Celery platform support](https://docs.celeryq.dev/en/stable/faq.html#does-celery-support-windows).

## Quick start (after v1 is built)
1. Download the classic **IBM Telco Customer Churn** CSV from Kaggle (check its license) and place it at `ml/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv`. It is git-ignored and never auto-downloaded.
2. Start the dependencies and configure `.env` as described above.
3. Run `& $churnBriefPython scripts/run.py bootstrap` from the project root to check the dataset, prepare and promote the model, migrate the database, and seed demo users and placeholder actions.
4. Run `& $churnBriefPython scripts/run.py up`, then open `http://localhost:3000`. Run `& $churnBriefPython scripts/run.py down` to stop the API, worker, beat, and web processes started by the runner.

Demo users (passwords come from `.env`): an **analyst** (uploads, builds campaigns) and a **manager** (approves campaigns).

## Documentation
| File | Purpose |
|---|---|
| `docs/DESIGN.md` | Data, ML spec, database schema, campaign math, API, screens |
| `docs/system-arch.md` | Components, module boundaries, model lifecycle, security, deployment |
| `docs/APPLICATION_FLOW.md` | User flows, state machines, error handling, acceptance checks |
| `docs/SPEC-ERRATA.md` | Historical decisions and change log (non-authoritative) |
| `docs/build-prompt.md` | Ordered implementation prompts |
| `docs/AGENT-TOOLING.md` | Optional agent skills and tools, per-prompt mapping, safety rules |
| `AGENTS.md` | Rules for coding agents |

## Evidence labels used in the UI
Predicted (model output), Assumed (editable business inputs), Calculated (predictions combined with assumptions), Simulated (synthetic data, v2 only).

## Data and privacy
Use only the public benchmark data in any hosted demo. Do not upload real customer data.

## Known limitations
Single static snapshot, random split, about 7k rows, no longitudinal data, no observed treatment effects. P9 verified 7,043-row Windows batch scoring in `2.304 s` worker time (`3.155 s` upload-to-complete) on `AMD Ryzen 7 7700 8-Core Processor` (`31.1 GB RAM`); interactive single-row p50/p95 and full benchmark suite will be added in P13.
