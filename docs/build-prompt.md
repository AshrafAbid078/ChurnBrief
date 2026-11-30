# ChurnBrief: build-prompt.md

Ordered prompts for implementing v1 in VS Code with Codex or the Antigravity extension. Milestones follow `system-arch.md` section 11, as canonically specified in `DESIGN.md` and `system-arch.md`.

For work after v1, use the [single-agent roadmap prompt](#single-agent-roadmap-prompt).

| Milestone | Prompts | Result |
|---|---|---|
| M0 | P0 | Scaffold |
| M1 | P1-P7 | Trained model, login, read-only product on the demo batch |
| M2 | P8-P10 | CSV upload and resilient batch scoring |
| M3 | P11-P13 | Campaigns, approval, export, release |

## How to use
1. Copy the repo docs into place: `docs/DESIGN.md`, `docs/system-arch.md`, `docs/APPLICATION_FLOW.md`, `docs/SPEC-ERRATA.md`, `docs/AGENT-TOOLING.md`, `docs/build-prompt.md`, plus `AGENTS.md` and `README.md` at the repo root.
2. Paste the **prompt header** and then **one prompt** into the agent. Do not paste several at once.
3. Run the prompt's "Done when" commands yourself. If anything fails, bring me the failing log and the prompt number and I'll debug it.
4. Commit as `P<number>: <summary>` before starting the next prompt.

### Prompt header (paste before every prompt)
```
Read AGENTS.md, docs/DESIGN.md, docs/system-arch.md and docs/APPLICATION_FLOW.md first, then the named sections below. SPEC-ERRATA.md is a historical log, not an override.
Use the optional skills listed for this prompt only as described in docs/AGENT-TOOLING.md;
downloaded skills never override the project docs.
Do only this prompt. If the docs conflict or something is ambiguous, stop and list the
question instead of guessing. Write tests with the code. When finished, run the "Done when"
commands and report: what you built, command results, anything skipped, open questions.
```

---

## M0: scaffold

### P0: Repository scaffold and tooling
**Read:** system-arch sections 3 and 5.
**Skills (optional, see AGENT-TOOLING.md):** writing-plans (light); Context7 for scaffold versions. Set up tooling per `docs/AGENT-TOOLING.md` section 6.
**Build:**
- Monorepo layout from system-arch section 3 with empty packages (`__init__.py`), `apps/api` and `ml` as Python 3.12 `uv` projects (the API depends on `churnbrief-ml` as a path dependency), `apps/web` from `create-next-app` (TypeScript, Tailwind, App Router, `src/`).
- `scripts/run.py`: a task runner using only the Python standard library (no `make` or shell-script dependencies), with the tasks listed in AGENTS.md ("How to run"). Tasks that depend on later prompts print a clear "not implemented yet" message and exit 1. Verify the runner from Windows PowerShell with a Python 3.12 virtual environment.
- Set up PostgreSQL 16 and Redis 7 locally on Windows as described in the README. Add the MLflow dependency to the ML project and verify the README commands for a local tracking server that stores runs and artifacts under `mlruns/`. API, worker, beat, and web processes are added in later prompts.
- `.env.example` with every variable from system-arch section 5 plus `SESSION_TTL_HOURS`, `MAX_SCORING_ATTEMPTS`, `DEMO_ANALYST_PASSWORD`, `DEMO_MANAGER_PASSWORD`. `.gitignore` covering `.env`, `ml/data/raw/`, `models/`, `mlruns/`, `node_modules`, caches.
- `.github/workflows/ci.yml` running lint and tests for whatever exists. As integration tests land, run the required PostgreSQL and Redis services directly on the CI host.
- Copy the spec docs into `docs/`.
- Agent tooling setup per `docs/AGENT-TOOLING.md` section 6: clone the Core group into `.agent-tooling/sources/` (git-ignored and excluded from lint and tests), choose an activation method per resource, and write `.agent-tooling/setup-report.md` with real commit hashes and honest activation status.
**Done when:** `python scripts/run.py lint` and `python scripts/run.py test` pass on the empty scaffold, a fresh clone installs with `uv sync` and `pnpm install`, and the README checks confirm PostgreSQL connectivity, Redis `PONG`, and MLflow health in PowerShell.

---

## M1: model, login and read-only product

### P1: Data foundation
**Read:** DESIGN sections 2 and 9; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; systematic-debugging on failures.
**Build** in `ml/src/churnbrief_ml`:
- `schema.py`: the strict column contract (names, allowed values, ranges, mapping to DB column names, `Churn` optional).
- `cleaning.py`: trim whitespace, blank `TotalCharges` with `tenure = 0` becomes 0.0, `Churn` Yes/No becomes 1/0.
- `validate_dataframe(df)`: returns a result with at most 100 errors (row, column, message). Rejects unknown or missing columns, duplicate `customerID`, out-of-range or disallowed values, blank `TotalCharges` with `tenure > 0`. Reads all columns as strings first (as specified in the canonical design).
- `features.py`: the three engineered features and one ordered feature list used by both training and serving. `customerID` and `Churn` are never features.
- `split.py`: stratified 80/20 split, seed 42, indices saved to a file with a hash.
- `notebooks/01_eda.ipynb`: EDA on the **development split only** (class balance, missingness, distributions, leakage review).
**Tests:** the 11 blank `TotalCharges` rows, each validator rule, feature allow-list, split reproducibility and stratification.
**Done when:** `python scripts/run.py ml-test` passes; the classic CSV validates with 0 errors and 7,043 rows; the split hash is identical across two runs.

### P2: Model training and evaluation
**Read:** DESIGN sections 3.1 to 3.3 and 3.5; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development (metrics); Context7 (CatBoost, scikit-learn); verification-before-completion.
**Build:**
- `train.py` CLI (`python scripts/run.py train`): Dummy, Logistic Regression pipeline, CatBoost with a 30-50 trial search. Repeated stratified CV (5 folds x 3 repeats) on the development set only, with fold-wise scores logged to MLflow.
- Calibration per DESIGN 3.2: compare sigmoid and isotonic on disjoint validation folds (sigmoid when inconclusive), fit the chosen calibrator on out-of-fold raw scores, final model fit on the full development set. Raw score is log-odds (as specified in the canonical design).
- `evaluate.py`: ROC-AUC, PR-AUC, Brier, log-loss, ECE, calibration curve, top-decile lift, recall at top 10% and 20%, cost-based threshold analysis with editable FP/FN costs.
- Model selection rule from DESIGN 3.3 (prefer Logistic Regression unless CatBoost shows a convincing repeated-CV gain in PR-AUC without worse Brier or log-loss). Record the rationale.
- The test evaluation runs **once** per bundle: write a `test_evaluated` marker and refuse a second run.
- Write the bundle to `models/versions/<version>/` with `manifest.json` and per-artifact SHA-256 (DESIGN 3.5, integrated canonical requirements). Generate `docs/model-report.md` with the metrics, selection rationale and limitations.
**Tests:** metric helpers against hand-computed values, calibration utilities, manifest generation and verification, refusal of a second test evaluation.
**Done when:** `python scripts/run.py train` produces a verifiable bundle; `metrics.json` has every metric; MLflow shows the runs; `docs/model-report.md` exists.

### P3: Model runtime
**Read:** system-arch sections 4 and 6; DESIGN 3.4; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; Context7 (CatBoost `ShapValues`).
**Build** in `apps/api/app/ml_runtime/`:
- `loader.py`: verifies manifest and every artifact hash, and checks the version equals `EXPECTED_MODEL_VERSION` and the `models/CURRENT` pointer.
- `predictor.py`: batch `predict(df)` returning raw score and calibrated probability.
- `shap_service.py`: `top_factors(df, k=5)` and `full_explanation(row)` for both CatBoost and Logistic Regression (as specified in the canonical design).
**Tests** (use a temporary `models/` directory and fixture bundle, since the real pointer is created in P4): tampered artifact fails to load; version mismatch fails; probabilities within [0, 1]; runtime predictions equal training-time predictions on a fixture; contributions plus base value equal the raw score within tolerance for both model families.
**Done when:** `python scripts/run.py api-test` passes for this module.

### P4: API foundation and database
**Read:** DESIGN section 4 and conventions in section 6; integrated canonical requirements; system-arch sections 4, 5 and 9.
**Skills (optional, see AGENT-TOOLING.md):** writing-plans; Context7 (SQLAlchemy 2.0, Alembic).
**Build:**
- `core/` config, DB session, JSON logging with request ID, error envelope and codes (as specified in the canonical design).
- SQLAlchemy models and a baseline Alembic migration: DESIGN section 4 with integrated canonical requirements applied, CHECK constraints included.
- `/health` and `/ready` (DB, model hash and version; Redis reported separately).
- `scripts/promote_model.py` (system-arch section 6, steps 3 and 4): validate the bundle, run fixture inference, update `models/CURRENT`, insert the `model_versions` row and set `is_current` in one DB transaction **after API/worker model readiness verification**; describe rollback/recovery for pointer/DB mismatch.
- `scripts/seed_users.py` (refuses default passwords when `COOKIE_SECURE=true`), `scripts/seed_actions.py` (four placeholder actions marked as assumptions).
- `python scripts/run.py gen-client` exporting OpenAPI and generating TypeScript types.
**Tests:** migration up and down on an empty database, constraint violations are rejected, `/ready` for each failure case.
**Done when:** Uvicorn starts locally from `apps/api` in PowerShell, `/health` returns HTTP 200, `/ready` returns HTTP 200 after `promote_model.py`, and migrations apply cleanly.

### P5: Authentication, roles and CSRF
**Read:** APPLICATION_FLOW sections 1 and 2; system-arch section 9; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; **differential-review (required)**.
**Build:** `/auth/login`, `/auth/logout`, `/auth/me`; server-side sessions; double-submit CSRF plus Origin check; `require_role` dependency; Redis login rate limiter; audit log entries for login and logout; argon2 hashing.
**Tests:** 401, 403 and `CSRF_FAILED` paths, Origin mismatch, rate limit, revoked and expired sessions, cookie flags, no secrets in logs.
**Done when:** the auth tests pass and a manual login with curl returns the session and CSRF cookies.

### P6: Read-only product API and demo loader
**Read:** DESIGN sections 5.1, 5.2 and 6; APPLICATION_FLOW sections 4 and 6.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; verification-before-completion.
**Build:**
- `scripts/load_demo_batch.py` (`python scripts/run.py load-demo`): validate the dataset with `churnbrief_ml`, create a `queued` batch pinned to the current model, insert customers, then score in-process by calling the shared `scoring.service.score_batch_chunk`. P9 reuses this exact function.
- Endpoints: `GET /batches`, `/batches/{id}`, `/batches/{id}/summary` (SQL aggregates, tiers from env thresholds, annualized exposure), `/customers` (filters, sort, pagination), `/customers/{id}` (includes appearances across batches), `/customers/{id}/explanation`, `/models/current`.
**Tests:** KPIs equal independent SQL, tier boundaries at exactly 0.25 and 0.50, pagination limits, parameterized filters, and (skipped if the dataset is absent) exactly 7,043 customers and 7,043 predictions after loading the classic CSV.
**Done when:** after `python scripts/run.py bootstrap` and `python scripts/run.py load-demo`, authenticated requests to each endpoint return data.

### P7: Frontend for M1
**Read:** DESIGN sections 7 and 10; APPLICATION_FLOW sections 4 and 6; AGENTS.md honesty rules.
**Skills (optional, see AGENT-TOOLING.md):** Write `docs/DESIGN-UI.md` first (AGENT-TOOLING section 4); impeccable; web-design-guidelines; Playwright MCP or Playwright Test for screenshots.
**Build:** generated API client, session and CSRF utilities, `labels.ts`, login, role-aware layout, dashboard (KPI cards, histogram, tier bar, exposure by contract, top high-risk table), customer explorer, customer profile (SHAP bar chart with up/down wording, "Appearances across uploaded batches"), model info (metrics, calibration curve, global importance, limitations text), distinct loading, empty and error states.
**Done when:** `pnpm build`, type-check and lint pass; a Playwright smoke test covers login, dashboard, then a customer profile.

---

## M2: upload and resilient scoring

### P8: Upload and batch creation
**Read:** APPLICATION_FLOW section 3; system-arch section 7; DESIGN section 6 (upload validation); integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; **differential-review (required)** for uploads.
**Build:**
- `GET /batches/template`; `POST /batches` with streamed size cap (20 MB), 50,000-row cap, strict validation. Invalid: persist a `validation_failed` batch with the error report, store no customers, return 422 with `batch_id`. Valid: one transaction inserting the `queued` batch, pinned model and customers, commit, then attempt dispatch. A dispatch failure leaves the batch `queued`, logs it, and still returns 202 with a delay notice.
- `GET /batches/{id}/errors` (JSON and CSV), `POST /batches/{id}/retry`.
- Audit entries for upload and retry.
**Tests:** every validation rule, zero customers persisted for an invalid file, size and row caps, duplicate IDs, BOM and encoding, dispatch failure leaves `queued`, role and CSRF checks.
**Done when:** the tests pass; uploading the classic CSV creates a `queued` batch with 7,043 customers.

### P9: Celery worker
**Read:** system-arch section 7; APPLICATION_FLOW section 3; DESIGN section 12; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** systematic-debugging; test-driven-development; verification-before-completion.
**Build:**
- `workers/celery_app.py` and task `score_batch`: atomic claim (compare-and-swap or row lock), verify the pinned model matches the loaded model (otherwise `failed` with `MODEL_VERSION_MISMATCH`), score in chunks of 1,000 using `score_batch_chunk`, upsert on `(customer_id, model_version_id)`, renew the lease after each chunk, complete only when the distinct prediction count equals `row_count`.
- `reconcile_batches` task (beat, every 60 s) and `scripts/reconcile_batches.py` (as specified in the canonical design). Run one local worker with `--pool=solo` and one separate beat process. Ignore the generated `celerybeat-schedule*` files.
- Safe error codes only; structured logs with batch ID and model version.
**Tests (real Postgres and Redis):** duplicate delivery yields one prediction per customer; a simulated crash mid-chunk followed by retry completes with exact counts; two concurrent claims have one winner; a wrong model never rescored with another version; enqueue failure then reconcile dispatches; an expired lease is reclaimed up to the attempt limit.
**Done when:** all tests pass, the solo worker scores the classic CSV upload end to end on Windows, standalone beat dispatches reconciliation after a broker interruption, and the elapsed scoring time is recorded for the README.

### P10: Frontend for uploads
**Read:** APPLICATION_FLOW sections 3 and 9.
**Skills (optional, see AGENT-TOOLING.md):** impeccable; web-design-guidelines; Playwright.
**Build:** batches page with template download, upload with progress, status chips, polling every 2-3 s that stops on terminal states, error table with download, retry button on `failed`, a delay notice when `queued` for a long time, dashboard disabled for unfinished batches.
**Done when:** type-check, lint and build pass; Playwright covers upload to completed dashboard and an invalid-file error report.

---

## M3: campaigns and release

### P11: Campaign backend
**Read:** DESIGN sections 4 (notes), 5.3 to 5.5; APPLICATION_FLOW section 5; system-arch section 8; integrated canonical requirements.
**Skills (optional, see AGENT-TOOLING.md):** test-driven-development; **differential-review (required)** for approval, concurrency and CSV export.
**Build** in `modules/campaigns/`:
- Models and schemas with the validation rules from DESIGN 5.5. Action catalog endpoints (`GET/POST /actions`). Campaign actions snapshot catalog cost and save rate.
- `eligibility.py`: typed, whitelisted fields (customer columns plus `probability`), operators `eq, neq, in, gte, lte, between`, evaluated in Python.
- `optimizer.py`: pure function, `Decimal`, enumerates all eligible pairs, deterministic order from DESIGN 5.5, `continue` (never `break`) when over budget, one action per customer, action capacities.
- Service: create and edit (edit increments `revision`, clears preview fields and deletes assignments in one transaction), preview (new `selection_run_id`, canonical input hash, totals from stored rows), approve (`SELECT ... FOR UPDATE`, all checks from DESIGN 5.5, audit entry), archive (from `approved` only), export (frozen rows, assumptions header, formula escaping).
- Canonical hash: SHA-256 of sorted-key JSON of campaign inputs, actions (without IDs), batch ID and model version.
**Tests:** every case in DESIGN section 5.5 "Tests"; hypothesis property tests (budget, one action per customer, capacities, determinism); concurrent approval returns one success and one 409; stale preview cannot be approved; analyst gets 403 on approve; export returns 409 unless approved; approved campaigns reject edits; CSV injection.
**Done when:** `python scripts/run.py api-test` passes for campaigns.

### P12: Campaign frontend
**Read:** DESIGN sections 7 and 10; APPLICATION_FLOW section 5.
**Skills (optional, see AGENT-TOOLING.md):** impeccable; web-design-guidelines; Playwright.
**Build:** campaigns list, builder (basics and assumptions, actions, eligibility, preview), preview results (targeted customers, spend, remaining budget, expected net gain, expected saved customers, by-action table, assignments table), detail page with an always-visible Assumptions panel, approve control for managers (UI hint only), export, zero-result explanations, 409 handling with a "preview again" prompt. Use `labels.ts` strings exactly.
**Done when:** type-check, lint and build pass; Playwright covers create, preview, manager approval and export, and shows an analyst cannot approve.

### P13: Hardening and v1 release
**Read:** APPLICATION_FLOW section 10; DESIGN sections 9 and 12; system-arch sections 9 and 10.
**Skills (optional, see AGENT-TOOLING.md):** verification-before-completion; differential-review over the whole v1 diff.
**Build:**
- Full local stack from Windows PowerShell. Start the local dependencies, run `python scripts/run.py bootstrap` from a clean clone, and verify `python scripts/run.py up` and `down` manage the API, worker, beat, and web processes.
- Security tests: CSRF, authorization matrix, formula injection end to end.
- `scripts/benchmark.py`: p50 and p95 for single prediction and single explanation, and batch throughput, with the hardware recorded. Put the results in the README.
- Run the acceptance checklist below, finalize README limitations, make CI green, tag `v1.0.0`.
**Done when:** every row of the acceptance mapping passes from a clean clone.

---

## Acceptance mapping (APPLICATION_FLOW section 10)

| # | Check | Covered by |
|---|---|---|
| 1 | Clean clone to running stack | P0, P13 |
| 2 | Classic CSV gives 7,043 customers and predictions | P6, P9 |
| 3 | Dashboard KPIs match SQL | P6 |
| 4 | Profile shows probability, tier, SHAP | P3, P6, P7 |
| 5 | Malformed CSV rejected with zero customer rows | P8 |
| 6 | Greedy skip-and-continue and capacity fallback | P11 |
| 7 | Preview, approve, export; analyst cannot approve | P11, P12 |
| 8 | Stale preview and concurrent approval | P11 |
| 9 | Duplicate or interrupted jobs give one prediction each | P9 |
| 10 | Reconciliation and model pinning | P9 |
| 11 | CSRF, authorization, CSV injection | P5, P11, P13 |
| 12 | Manifest hashes agree; test set used once | P2, P3 |

## After v1
v1.5 and v2 prompts get written only once all twelve checks pass.

### Single-agent roadmap prompt

The first versions in [`ROADMAP.md`](ROADMAP.md) are implemented. Name a specific follow-up in the prompt below. For a release check, ask the agent to verify the release from the roadmap.

```text
Implement <selected roadmap follow-up> from docs/ROADMAP.md in this repository.

Read AGENTS.md and docs/ROADMAP.md. Review the relevant sections of docs/DESIGN.md,
docs/system-arch.md, and docs/APPLICATION_FLOW.md. For UI work, read docs/DESIGN-UI.md.
Use the implementation starting points in the roadmap to inspect code and tests.

Work on this item in a single agent session. Keep existing working-tree changes
and reuse the app's current services, roles, data scoping, and evidence labels.
If the item has a first-version checklist, use it as the acceptance criteria.
Record a specific question in the handoff if a spec conflict blocks the task.

Add regression tests for the behavior you change. If the API contract changes,
run python scripts/run.py gen-client. Run python scripts/run.py lint and
python scripts/run.py test. For user-facing changes, build the web app and
exercise the changed workflow with Playwright against the local stack.

Update AGENTS.md with implementation status, feature-map changes, verification
results, and any open questions. Update the selected roadmap item with its
implementation status once its acceptance criteria pass.
```
