# ChurnBrief: system-arch.md (Revised)

Companion documents: `DESIGN.md`, `APPLICATION_FLOW.md`. Scope: V1 modular monolith, V1.5 optional analytics, V2 optional advanced optimization. **The API is the only application that accesses PostgreSQL from the user-facing path.**

## 1. Overview

```mermaid
flowchart TD
  Browser[Browser] -->|HTTPS, credentialed requests + CSRF| Web[Next.js UI apps/web]
  Web -->|REST /api/v1| API[FastAPI modular monolith apps/api]
  API --> DB[(PostgreSQL)]
  API -->|publish job after DB commit| Redis[(Redis broker)]
  Redis --> Worker[Celery worker, same Python project as API]
  Beat[Celery beat scheduler] -->|schedule reconciliation| Redis
  Worker --> DB
  API --> Artifacts[(Versioned model artifacts)]
  Worker --> Artifacts
  Train[ml/ training scripts] --> MLflow[MLflow: experiment tracking]
  Train --> Stage[Staged artifacts, checksums and manifest]
  Stage -->|promote with controlled rollout| Artifacts
  API --> Readiness[Health/readiness and JSON logs]
```

Modules: `auth`, `batches`, `customers`, `scoring`, `explain`, `campaigns`; deferred V1.5 modules: `simulator`, `segments`, `reports`. Keep actual model inference within `ml_runtime`, imported only by API/worker adapters. No separate model inference microservice.

## 2. Architecture decision records

| ADR | Decision | Rationale / consequence |
|---|---|---|
| 01 | Modular monolith | Simpler transactional consistency, deployment, and local development |
| 02 | Versioned local model artifacts | Runtime independent of MLflow availability; startup verifies manifest/checksums |
| 03 | MLflow for experiments/metadata, not serving | Training run history; no registry dependency for inference |
| 04 | Shared `churnbrief_ml` package | Shared transformations and feature ordering, tested for training-serving parity |
| 05 | Separate single calibration artifact | Explains raw CatBoost scores with SHAP; calibrated probability comes from a separately validated calibrator |
| 06 | Celery for batch scoring and reports | Interactive inference stays synchronous within bounded latency; exports may stay synchronous at V1 scale |
| 07 | OpenAPI-generated typed TS client | No manually maintained API payload types |
| 08 | Strict Telco CSV input contract | No arbitrary mapping in V1; unknown columns rejected |
| 09 | HttpOnly auth cookie + CSRF defenses | Role-based API checks; CSRF required on state-changing actions |
| 10 | Pinned model version per batch | Avoid mixing model predictions across retries or during promotion |
| 11 | Transactional preview and approval | Preserve immutable approved snapshot even if catalog defaults later change |
| 12 | Reconcile queued batches | Close DB-commit/broker-enqueue failure window without adding a full outbox service |

## 3. Repository layout

```text
churnbrief/
  apps/
    api/
      app/
        main.py
        core/                config.py security.py csrf.py db.py deps.py logging.py
        modules/
          auth/              router.py schemas.py service.py models.py
          batches/           router.py schemas.py service.py models.py
          customers/         router.py schemas.py service.py models.py
          scoring/           router.py schemas.py service.py
          explain/           router.py schemas.py service.py
          campaigns/         router.py schemas.py service.py models.py optimizer.py
          simulator/         # V1.5
          segments/          # V1.5
          reports/           # V1.5
        ml_runtime/          loader.py predictor.py shap_service.py
        workers/             celery_app.py tasks.py reconciliation.py
      alembic/
      tests/
      pyproject.toml
    web/
      src/app/              login dashboard batches customers campaigns model
      src/components/       charts tables forms
      src/lib/              generated API client, session + CSRF utilities
      package.json
  ml/
    src/churnbrief_ml/        schema.py cleaning.py features.py train.py evaluate.py calibrate.py explain.py
    notebooks/              01_eda.ipynb 02_models.ipynb
    data/                   raw/ is gitignored; README documents download
    tests/
  models/
    versions/<version>/     immutable artifact bundle; gitignored
    current                 pointer or atomic directory reference to deployed version
  scripts/                  seed_users.py seed_actions.py promote_model.py run.py reconcile_batches.py
  docs/                     DESIGN.md system-arch.md APPLICATION_FLOW.md build-prompt.md
  README.md AGENTS.md .env.example .github/workflows/ci.yml
```

## 4. Module boundaries and data ownership

- Routers own HTTP validation and auth dependencies; business logic belongs in services; cross-module calls use service interfaces, never router imports or ad hoc cross-module ORM writes.
- Only `ml_runtime` imports CatBoost/SHAP/joblib; `churnbrief_ml` contains no web, auth or database dependencies.
- Use SQLAlchemy 2.0 per-request or per-worker-task sessions, explicit transactions; no DB connection shared across worker processes.
- `batches` owns batch status and customer ingestion; `scoring` owns prediction writes; `campaigns` owns preview/approval/assignment state; `auth` owns users and roles.
- All customer and campaign queries are scoped by an explicit batch identifier. No UI direct DB access.

## 5. Runtime components

| Service | Technology | Port | Deployment notes |
|---|---|---:|---|
| web | Next.js, TypeScript, Tailwind, Recharts | 3000 | Browser client; `NEXT_PUBLIC_API_URL` points to HTTPS API |
| api | FastAPI, Python 3.12, Uvicorn | 8000 | Loads and verifies pinned model bundle at startup; role/CSRF validation |
| worker | Celery from `apps/api` | — | One Windows worker with the solo pool. Loads the same model version as the API. |
| beat | Celery beat from `apps/api` | — | Separate scheduler process. Dispatches reconciliation every 60 seconds. |
| postgres | PostgreSQL 16 | 5432 | Local service with a persistent data directory and Alembic migrations |
| redis | Redis 7 | 6379 | Local Celery broker and result backend, bound to loopback |
| mlflow | MLflow tracking service | 5000 | Local training process with runs and artifacts under `mlruns/` |

Run the stack from Windows PowerShell using the [README setup](../README.md#windows-setup). Run PostgreSQL 16 as a Windows service and the Redis 7 Windows build as a local process. Start the loopback-only MLflow process before training. The API, worker, and beat use the same Python project, and the API and worker share the local model directory. The browser accesses the web and API on localhost. MLflow is independent of API and worker serving.

Suggested environment: `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, `SESSION_TTL_HOURS`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `WEB_ORIGIN`, `NEXT_PUBLIC_API_URL`, `CSRF_SECRET`, `MODEL_DIR`, `EXPECTED_MODEL_VERSION`, `MLFLOW_TRACKING_URI`, `RISK_HIGH_THRESHOLD`, `RISK_MEDIUM_THRESHOLD`, `MAX_UPLOAD_MB`, `MAX_UPLOAD_ROWS`, `MAX_SCORING_ATTEMPTS`. Never commit actual secrets.

## 6. Model lifecycle: promotion is controlled deployment

1. Run training/evaluation in `ml/` and log metrics to MLflow. Select model using development folds; evaluate final candidate once on untouched test data.
2. Export immutable artifact bundle to `models/versions/<version>/`, including model, calibrator, ordered feature schema, SHAP summary, metrics and `manifest.json` with model family, data/commit hashes and SHA-256 checksum for each artifact.
3. `promote_model.py` validates the bundle and runs fixture inference with the intended raw-score/calibrator interface. It does **not** overwrite a live directory file by file.
4. In a single-instance demo, promote under maintenance/controlled rollout: stop scoring intake, atomically replace the **plain text file `models/CURRENT`** (not a symlink), restart both API and worker with the same `EXPECTED_MODEL_VERSION`, verify both report the same loaded version, then update the DB `is_current` flag in one transaction after readiness verification. If the validation fails, revert the pointer and restart the previous bundle. Document that filesystem + DB cannot be made one atomic transaction; readiness is the safety barrier.
5. A batch pins `model_version_id` when created. The worker must use the pinned version or reject/requeue the batch for compatible processing; never silently rescore with a different version. If an old model is unavailable after promotion, mark the batch `failed` with `MODEL_VERSION_MISMATCH` and allow analyst retry only after the pinned bundle is available.
6. Every prediction stores its actual model version. Model metadata in the UI is descriptive, never a guarantee that model accuracy generalizes to other populations.

### Session authentication and request security
Server-side sessions are stored in `sessions` with token/CSRF hashes, expiry and revocation; no JWT. The `churnbrief_session` token cookie is HttpOnly and `churnbrief_csrf` is readable by JS. For authenticated POST/PUT/PATCH/DELETE, require matching `X-CSRF-Token` and check request Origin/Referer equals `WEB_ORIGIN`. `SESSION_TTL_HOURS=8` absolute; logout revokes session. Redis limits failed logins to 5 per 15 minutes per (email, IP). Exact origin with credentials is mandatory for CORS.

## 7. Batch scoring, task delivery and recovery

- Request: stream and cap upload size (20 MB), parse and validate at most 50,000 rows; return 422 with a persisted `validation_failed` batch id and bounded validation report on invalid input; do not insert customers in that case.
- On valid input, in **one DB transaction** persist batch (`queued`, pinned model version) and customers. Commit before enqueueing.
- After commit, attempt task dispatch. If Redis is unavailable, the batch remains queued. A reconciliation command (`scripts/reconcile_batches.py`) scans queued batches without active claims and retries dispatch; dispatch may be duplicated, hence workers must be idempotent.
- Worker claims a batch with an atomic state transition/DB row lock, increments `scoring_attempt`, sets `started_at`, checks pinned model/version. It scores in chunks of 1,000 and bulk-upserts unique predictions `(customer_id, model_version_id)`.
- Progress (scored row count) is derived from the number of distinct predictions under the pinned version. A duplicated task must not increment progress twice. Completion requires the count to equal `row_count`.
- Worker failure leaves a retriable `failed` state and a safe error code; analysts can retry without changing data or version. Stale `scoring` attempts are reclaimed using a heartbeat/lease and a bounded retry policy. Ensure only one active worker claim at a time; Celery `acks_late` alone does not guarantee exactly-once delivery.
- If a failed batch has valid partial predictions, the retry upserts/reuses them, recomputes counts and eventually completes. Upserts plus state checks yield exactly-once *effects*, not exactly-once execution.

## 8. Campaign consistency and approval

- Greedy optimizer enumerates all eligible customer/action pairs and uses deterministic sort; expensive candidate does not terminate the scan. Action capacities and one-action-per-customer are enforced during selection. Final totals come from selected rows.
- Preview runs in a DB transaction, replaces prior assignments, persists `selection_run_id`, `revision`, `preview_revision`, canonical `preview_input_hash`, and immutable preview totals.
- Edit invalidates preview and assignments in a transaction and increments revision. Catalog changes do not mutate already-previewed action assumptions because campaign actions snapshot their cost and save rate.
- Approval uses a DB row lock and checks: manager role, previewed state, same revision/hash, completed batch, expected pinned model, consistent selected rows. It writes approved state plus audit log atomically. Concurrent duplicate approvals return 409.
- Approved campaign rows and snapshot assumptions are immutable. Export reads frozen rows and escapes spreadsheet-formula cells; every export includes explicit `Assumed, not measured` metadata.

## 9. Security

- HttpOnly opaque server-side session cookie, `Secure=true` in production, `SameSite=Lax` where app and API are same-site subdomains; narrow cookie domain/path. If truly cross-site, `SameSite=None; Secure` and review browser third-party cookie limitations; prefer same-site deployment or reverse proxy.
- CSRF token validation on all state-changing authenticated routes, supported by Origin/Referer checks. CORS uses only `WEB_ORIGIN` and `allow_credentials=true`; no wildcard.
- Argon2id or bcrypt hashing, login rate limit, no public registration, server-side role checks, absolute session expiry and DB revocation on logout.
- Size and row limits, schema allow-list and typed validation, no dynamic SQL from eligibility rules, escaped formula-leading CSV exports, restricted error exposure, audit writes on sensitive operations.
- Host only public benchmark Telco data; no real PII in public demo. Do not log cookies, full CSV rows or secrets.

## 10. Observability, deployment and acceptance

- Structured JSON logs with request ID, job ID, batch ID, model version and redacted customer identifiers; record state transitions and worker failures.
- `/health`: process alive; `/ready`: database and validated loaded model readiness, and model-version consistency. Redis availability reported separately or used to gate upload/dispatch while leaving read-only endpoints functional.
- No real drift claims from the snapshot dataset. V2 simulated drift experiments must be prominently labeled synthetic.
- From a clean clone, start the local dependencies, then run `python scripts/run.py bootstrap` to prepare the dataset and artifacts, apply database migrations, and seed demo users. Run `python scripts/run.py up` to start the API, worker, beat, and web processes. Document required dataset access and licenses. Optionally host Next.js and API under one registrable domain.
- Performance targets are goals only: measure p50/p95 single prediction/profile explanations and batch throughput on documented hardware before publishing numbers.
- CI checks ML unit tests, feature parity, API/integration tests, worker redelivery/crash recovery, campaign stale/duplicate approval, CSV injection, frontend type checks and a representative Playwright flow. Integration jobs run PostgreSQL 16 and Redis 7 directly on the CI host.

## 11. Release boundaries

- **V1 milestones:** M1 training + read-only dashboard; M2 CSV validation and resilient batch scoring (login/roles are M1); M3 campaign preview, approval and export.
- **V1.5:** sensitivity simulator, segmentation, PDF/CSV reports.
- **V2:** ILP optimizer with comparison to greedy; synthetic uplift and simulated drift as *test harnesses*, not evidence of measured treatment effects or live drift.

## Canonical runtime and task-runner conventions

- Use `python scripts/run.py <task>` from Windows PowerShell. The standard-library runner can use an existing Python 3.12 virtual environment. Supported tasks are `bootstrap`, `up`, `down`, `migrate`, `seed`, `train`, `promote`, `load-demo`, `gen-client`, `lint`, `test`, `ml-test`, `api-test`, and `web-test`. No Makefile or shell-based bootstrap. `bootstrap` requires a manually supplied licensed CSV and must fail clearly if absent. `down` stops the application processes started by `up`. The local dependencies are managed separately.
- Persisted batch states are only `validation_failed`, `queued`, `scoring`, `completed`, `failed`; `validating` exists only inside request processing. There is no `blocked` or persisted `uploaded` state. M1 contains authentication and read-only APIs; M2 contains upload and resilient scoring.
- Run one Celery worker with `--pool=solo` and one standalone Celery beat scheduler. Beat dispatches reconciliation every 60 seconds. Celery's native Windows worker is outside upstream support, so validate scoring and recovery in P9. Use 5-minute renewable attempt-fenced claims and `MAX_SCORING_ATTEMPTS=3`. Count progress from distinct predictions in the database. There is no `scored_rows` column.
- On missing pinned model version, fail the batch with `MODEL_VERSION_MISMATCH`; after restoration, analyst retries from `failed` to `queued`.
