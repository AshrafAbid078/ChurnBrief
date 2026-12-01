# ChurnBrief: Project implementation map

This file documents how ChurnBrief is implemented and how its features work in code. It is written for agentic coding sessions (Codex, Antigravity). Read it before making changes so you do not duplicate or break existing behavior.

**Update this file at the end of every build prompt** (Implementation status, Feature map, Agent handoff). If code and this file disagree, fix whichever is wrong and say so in the handoff.

> **Current status:** P0–P13 are complete. The 12 v1 acceptance checks passed in an isolated Windows clone. The `v1.0.0` tag is on the Git remote. Post-v1 maintenance and all five first-version roadmap items are implemented. The local workspace includes the dashboard mockup, public documentation, public feedback with a manager inbox, and password visibility. The latest migration is `0004_homepage_feedback`. See the [CI workflow runs](https://github.com/AshrafAbid078/ChurnBrief/actions/workflows/ci.yml) for hosted results by commit. Last updated 2026-12-01.

## Read order and source of truth

1. `docs/DESIGN.md`, `docs/system-arch.md`, `docs/APPLICATION_FLOW.md` (canonical source of truth)
2. [`docs/build-prompt.md`](docs/build-prompt.md) (v1 prompts and the post-v1 agent workflow)
3. [`docs/ROADMAP.md`](docs/ROADMAP.md) (scope, priority, and code entry points for requested post-v1 work)
4. This file (how it is wired, rules, current state)
5. `docs/AGENT-TOOLING.md` (optional skills and tools; anything downloaded ranks below all of the above)

If anything is ambiguous or two docs disagree, **stop and write the question down** instead of guessing. Do not edit the spec docs unless a prompt says so. Report conflicts in the handoff.

For a request to implement a roadmap item, use the [single-agent roadmap prompt](docs/build-prompt.md#single-agent-roadmap-prompt). Work on one item and use the [roadmap's code entry points](docs/ROADMAP.md#implementation-starting-points) to find its implementation and tests.

## Implementation status

Mark a row `Done` only when its "Done when" commands in `build-prompt.md` pass.

| Prompt | Milestone | Area | Status |
|---|---|---|---|
| P0 | M0 | Scaffold, task runner, local services, CI | Done |
| P1 | M1 | Data foundation (schema, cleaning, validation, features, split) | Done |
| P2 | M1 | Training, calibration, evaluation, model bundle | Done |
| P3 | M1 | Model runtime (loader, predictor, SHAP) | Done |
| P4 | M1 | API foundation, migrations, promote script | Done |
| P5 | M1 | Auth, sessions, CSRF, roles | Done |
| P6 | M1 | Read-only API and demo loader | Done |
| P7 | M1 | Frontend: login, dashboard, customers, model info | Done |
| P8 | M2 | Upload and batch creation | Done |
| P9 | M2 | Celery worker, reconciliation | Done |
| P10 | M2 | Frontend: uploads | Done |
| P11 | M3 | Campaign backend | Done |
| P12 | M3 | Campaign frontend | Done |
| P13 | M3 | Hardening, benchmark, v1.0.0 | Done |

The P15 workspace and public site release has verification results in the [agent handoff](#2026-12-01-p15-release-checks).

The [README](README.md) documents the live site, workspace features, technology stack, CatBoost evaluation, and local setup. Its [header](#2026-12-01-readme-header) gives readers direct access to the demo and setup.

The [ChurnBrief cloud demo](https://churn-brief-eight.vercel.app/) runs on Vercel Hobby, Render Free, and Neon Free. The deployed branch is `deploy/render-smoke`. Hosted scoring and the restored database were verified. See [DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Project layout

```
churnbrief/
  apps/
    api/                   FastAPI + SQLAlchemy 2.0 (sync) + Alembic + psycopg 3
      app/
        main.py            create_app(): CORS, routers, error handlers, /health, /ready
        core/              config, db session, security (sessions, CSRF), deps, logging, audit
        modules/<domain>/  router.py, schemas.py, service.py, models.py (one folder per domain)
        modules/__init__.py  ALL_ROUTERS registry (see "How the app is wired")
        ml_runtime/        loader.py, predictor.py, shap_service.py (only place that imports CatBoost/joblib)
        workers/           celery_app.py, tasks.py, reconciliation.py
      alembic/versions/    migrations
      tests/
    web/                   Next.js (App Router) + TypeScript + Tailwind + Recharts
      src/app/             routes: login, dashboard, batches, customers, campaigns, model
      src/components/      charts, tables, forms
      src/lib/             generated API client, session + CSRF helpers, labels.ts
  ml/
    src/churnbrief_ml/       schema, cleaning, validation, features, split, train, evaluate, calibrate, explain
    notebooks/             01_eda.ipynb (development split only)
    data/raw/              git-ignored; user places the Telco CSV here
    tests/
  models/
    versions/<version>/    immutable bundles (git-ignored)
    CURRENT                plain text file containing the active version (no symlinks)
  scripts/                 run.py (task runner), promote_model.py, seed_users.py, seed_actions.py,
                           load_demo_batch.py, reconcile_batches.py, benchmark.py
  docs/                    DESIGN.md, system-arch.md, APPLICATION_FLOW.md, SPEC-ERRATA.md, build-prompt.md,
                           AGENT-TOOLING.md, DESIGN-UI.md (created in P7), ROADMAP.md
  .agent-tooling/          git-ignored: sources/ (cloned skills) and setup-report.md; never shipped or linted
  AGENTS.md  README.md  .env.example  .github/workflows/ci.yml
```

## Tech stack (locked; no substitutions without asking)

- **Backend:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0 (sync) with psycopg 3, Alembic, Celery + Redis, `argon2-cffi`.
- **ML:** pandas, scikit-learn, CatBoost, MLflow (training and comparison only, never needed at runtime).
- **Frontend:** Node 20 LTS, pnpm, Next.js App Router, TypeScript strict, Tailwind, Recharts, TanStack Query, `openapi-typescript` (generated types), Playwright, ESLint.
- **Data/infra:** PostgreSQL 16 as a Windows service and Redis 7 as a local Windows process. MLflow runs locally for training.
- **Auth:** server-side sessions. Opaque HttpOnly cookie `churnbrief_session` plus a readable `churnbrief_csrf` cookie echoed in `X-CSRF-Token` (DESIGN section 8). No JWT, no tokens in `localStorage`.
- New dependencies need a one-line reason in the commit message.

## How the app is wired

### Backend app factory (`apps/api/app/main.py`)
- `create_app()` loads settings, configures CORS (only `WEB_ORIGIN`, credentials on), includes every router from `app/modules/__init__.py` under prefix `/api/v1`, registers the error-envelope handlers, and exposes `/health` and `/ready` (not under `/api/v1`).
- `app/modules/__init__.py` imports each module's `router` and collects them in `ALL_ROUTERS`. **A new router must be added to that list or it is never mounted.**
- The API loads and verifies the model bundle at startup (`ml_runtime/loader.py`). `/ready` fails if the bundle is missing, tampered with, or not the expected version.

### Routing convention
- Each module's `router.py` creates `APIRouter(prefix="/<domain>", tags=[...])`, so final paths are `/api/v1/<domain>/...`.
- Routers handle HTTP only. Business logic is in `service.py`. Cross-module calls go through services, never through another module's router or ORM writes.
- Every state-changing endpoint writes an `audit_log` row through `core/audit.py` (login, logout, upload, retry, preview, approve, archive, export).
- Errors use the envelope `{"error": {"code", "message", "details"}}` with the codes in historical change note E12.

### Worker (`apps/api/app/workers/`)
- Runs from the same Python project as the API. Task `score_batch(batch_id)` claims a batch atomically, scores in chunks of 1,000 using `scoring.service.score_batch_chunk`, upserts predictions, and completes only when the distinct prediction count equals `row_count`.
- One standalone Celery beat process schedules `reconcile_batches` every 60 s (historical change note E6).

### Frontend (`apps/web/src`)
- The browser talks only to FastAPI through `NEXT_PUBLIC_API_URL`. Nothing in `apps/web` touches a database.
- `src/lib/api` is the generated client plus a thin wrapper that sends cookies, attaches `X-CSRF-Token` on writes, and redirects to `/login` on 401.
- All user-facing evidence labels come from `src/lib/labels.ts`. Never retype them in components.
- Batch status uses TanStack Query polling (2-3 s) that stops on terminal states.

## Data model (key tables)

- `users(id, email, role, is_active)`: roles `analyst`, `manager`. `sessions(token_hash, csrf_hash, expires_at, revoked_at)`.
- `model_versions(version, metrics, feature_schema, data_sha256, is_current)`: exactly one `is_current` (partial unique index).
- `upload_batches(status, row_count, error_report, model_version_id, scoring_attempt, lease_expires_at, error_code)`: statuses `validation_failed | queued | scoring | completed | failed`. A batch pins its model at creation.
- `customers(batch_id, external_id, <Telco columns>, churn_label?)`: unique per `(batch_id, external_id)`.
- `predictions(customer_id, model_version_id, churn_probability, raw_score, top_factors)`: unique per `(customer_id, model_version_id)`, written with upserts.
- `action_catalog`, `campaigns`, `campaign_actions` (snapshot of cost and save rate), `campaign_assignments` (frozen preview rows), `campaign_outcomes` (pilot tracking + seeded treatment/holdout cohort split preserving campaign and model attribution), `audit_log` (append-only).
- Campaign preview jobs persist the request ID, requester, lease, attempt and latest error on `campaigns`. Manager return feedback (`returned_by`, `returned_at`, `return_comment`, `return_revision`) and pilot holdout metadata (`holdout_rate`, `holdout_seed`, `followup_window_days`) are also stored on `campaigns` via migration `0003_roadmap_review_outcomes`. The assignment index orders a single frozen selection run by rank.
- `feedback_messages(id, message, created_at)` stores homepage feedback from migration `0004_homepage_feedback`. The submission audit entry records the generated ID. The timestamp and ID index supports newest-first pagination.
- Risk tier is **never stored**. It is computed on read from probability and `RISK_HIGH_THRESHOLD` / `RISK_MEDIUM_THRESHOLD`.

## Authentication and authorization pattern

- `get_current_user` resolves the session cookie to a `User` (rejects expired or revoked sessions).
- `require_role("analyst")` and `require_role("manager")` are FastAPI dependencies. Permissions are in the role matrix in `APPLICATION_FLOW.md` section 1. Hiding a button in the UI is never authorization.
- Authenticated state-changing endpoints enforce CSRF by matching the header, cookie, session hash, and `WEB_ORIGIN`. The public `/feedback` submission checks `Origin` or `Referer` against `WEB_ORIGIN` and applies a per-IP Redis limit.
- Data scoping: every customer, prediction and campaign query is filtered by an explicit `batch_id` (or the campaign's batch). Never return rows across batches unless the endpoint is the "appearances across uploaded batches" lookup.

## Feature map

### Cloud demo

- `render.yaml` configures separate native Python web services for FastAPI and Celery worker plus Beat, with Render Key Value as the Redis broker in the same region. `scripts/start_render.sh` stages the same model bundle on both systems and supervises the worker processes. When configured, the API sends a liveness request to wake the jobs service on batch scoring or queued campaign preview dispatch. Neon stores application data.
- `scripts/render_model_bundle.py` packs the ignored active and retained model versions into a Render secret file. The normal API and worker loaders verify artifact hashes during startup. `apps/web/next.config.ts` can forward API requests to Render under the Vercel frontend origin to keep login and CSRF same-origin.

### Public documentation

- `README.md` is the GitHub entry point for the hosted site. Its centered header links to the demo, public guide, setup, model, and deployment and shows the primary technology badges. The page directory links to feedback and sign-in. The body covers workspace roles, features, the stack by layer, model inputs and selection, calibrated holdout metrics, deployment architecture, and Windows setup.
- `app/documentation/page.tsx` is a public guide to the workspace. It explains the analyst and manager roles, scoring and upload status, dashboard metrics, customer explanations, segments, campaign comparison and approval, pilot follow-up, model evaluation, and feedback. Homepage navigation and desktop and mobile workspace help link to `/documentation`. `PublicHeader` supplies the shared mobile menu and theme toggle. `DocumentationContents` shows the same topic links in a desktop sidebar and narrow-screen dropdown.

### Homepage feedback and password visibility

- `app/page.tsx` introduces analyst and manager workflows and answers common demo, upload, and pilot questions. `HomeFeedbackForm` submits short public messages to `POST /api/v1/feedback`. `modules/feedback` validates and saves a message with its audit entry in one transaction. The shared `core/body_limit.py` bounds the feedback request at 32 KiB and retains the existing CSV upload bounds. The public endpoint accepts up to five submissions per IP in ten minutes.
- Managers use the role-gated `/feedback` inbox and paginated `GET /api/v1/feedback`. The inbox uses the existing server-side session and stores feedback locally in PostgreSQL.
- `app/login/page.tsx` uses a keyboard-accessible eye button to toggle password visibility and masks the input on submit.

### Frontend UI refresh

- `components/ui/BrandIdentity.tsx` renders the blue and teal interlocking mark from `apps/web/public/brand/churnbrief-mark.png` with the product wordmark. The app serves the matching blue tile from `app/favicon.ico` for browser tabs.
- `app/globals.css` defines theme-aware color tokens for the shell, charts, forms, and status treatments. `lib/theme.ts`, `app/layout.tsx`, and `components/ui/ThemeToggle.tsx` apply the device preference or a saved light/dark choice before paint and expose a keyboard-accessible toggle on the home, sign-in, and workspace screens.
- `components/charts/ChartTooltip.tsx` applies theme tokens to Recharts tooltip values and hover highlights, wraps long values, and aligns the tooltip with the chart's left edge when the plot is too narrow to contain it beside the active point.
- The home and sign-in pages use locally hosted Instrument Serif for display headings. `components/AppShell.tsx` supplies the slate desktop sidebar, live signed-in account, help link, and session-persisted collapse control. The mobile menu retains the same navigation. Readiness errors still appear in the workspace.
- The dashboard leads with the selected batch and Explore customers action, followed by four KPIs in two columns and a full-width blue histogram with threshold labels. The header omits the routine model-version status, and the scored-customer card identifies the active batch. The cards, charts, and lower risk details use the selected batch summary. Read the current guidance in [DESIGN-UI.md](docs/DESIGN-UI.md).

### Roadmap 2–5: Manager review & PDF reports, CSV import preview, Customer segments, Campaign outcome tracking

- **Roadmap 2 — Manager review & one-page PDF report (`apps/api/app/modules/campaigns/{service,pdf_report,router}.py`, `apps/web/src/app/campaigns/[id]/page.tsx`):** Managers can return a `previewed` campaign with a required comment via `POST /api/v1/campaigns/{id}/return` (`require_role(UserRole.MANAGER)` + CSRF + `SELECT ... FOR UPDATE`), which clears the preview snapshot & assignments back to `draft`, persists return feedback on `campaigns`, writes `campaign.return` to `audit_log`, and requires a fresh preview before approval. Approved campaigns expose `GET /api/v1/campaigns/{id}/report.pdf` (pure-Python PDF 1.4 generator, zero new dependencies) summarizing budget, action totals, assumptions (`Assumed, not measured`), net gain (`Calculated scenario`), pinned model version, and approval metadata, logged as `campaign.report_export`.
- **Roadmap 3 — CSV import preview (`apps/api/app/modules/batches/{ingest,router}.py`, `apps/api/app/core/body_limit.py`, `apps/web/src/components/forms/BatchUploadPanel.tsx`):** Analyst-only `POST /api/v1/batches/preview` streams bounded CSV uploads, checks `file_sha256` against `upload_batches` to flag exact repeat uploads, auto-suggests and applies column mappings to the strict Telco schema, runs `churnbrief_ml.validation.validate_dataframe`, and returns errors and sample rows with **zero DB writes**. Final submission (`POST /api/v1/batches` with optional `column_mapping`) still runs the existing strict validator before persisting or rejecting.
- **Roadmap 4 — Customer segments (`apps/api/app/modules/batches/service.py`, `apps/api/app/modules/customers/{service,router}.py`, `apps/web/src/app/segments/page.tsx`, updated `/customers` and `/campaigns/new`):** `GET /api/v1/batches/{id}/segments` partitions completed batches into 6 named descriptive groups by contract type, tenure, and predicted risk tier, reporting group size, share, avg risk, and **Annualized revenue exposure**. Users can open exact matching customers in Customer Explorer (`min_tenure`, `max_tenure`, multi-contract filter) and analysts can click `Draft campaign` to carry batch, `min_probability`, and whitelisted eligibility rules into `/campaigns/new`.
- **Roadmap 5 — Campaign outcome tracking (`apps/api/app/modules/campaigns/{models,outcomes,router}.py`, `apps/web/src/components/campaigns/CampaignOutcomesPanel.tsx`):** Approved campaigns support pilot outcome tracking (`POST /campaigns/{id}/outcomes/initialize`, `GET /campaigns/{id}/outcomes`, `PATCH /campaigns/{id}/outcomes/{outcome_id}`, `GET /campaigns/{id}/outcomes/export`). Initialization deterministically splits frozen assignments into `treatment` and `holdout` cohorts using a seeded RNG while preserving `campaign_id`, `model_version_id`, and `selection_run_id`. Holdout rows block outreach/acceptance edits (`422`) while recording follow-up churn so treatment vs. holdout churn rates and observed retention lift are calculated cleanly alongside static-benchmark disclaimers.

### Roadmap 1: Campaign Comparison (first version)

- **Duplicate campaign API (`POST /api/v1/campaigns/{id}/duplicate`):** Analyst-only endpoint (`require_role(UserRole.ANALYST)` + CSRF) that clones a campaign and its campaign-owned `CampaignAction` snapshots (cost, assumed save rate, capacity, eligibility — never live catalog defaults) into a new independent `draft` at `revision=1` on the same completed batch and logs `campaign.duplicate` with `source_campaign_id` in `audit_log`.
- **Campaign comparison API (`GET /api/v1/campaigns/compare?left_id=...&right_id=...`):** Available to analysts and managers. Validates distinct IDs, verifies shared batch and pinned model version, and checks preview freshness (`ready`, `running`, `missing`, `stale`) against `preview_revision`, `selection_run_id`, `preview_totals`, canonical input SHA-256 hash, and completed batch prediction count. Returns specific `blocking_reasons` naming whichever campaign needs another preview when not comparable, or exact `Decimal` deltas (spend, remaining budget, targeted customers, expected saved customers, expected net gain), aligned per-action comparison rows with `assumptions_differ` detection, and frozen customer-reach overlap counts when comparable.
- **Comparison & duplicate UI (`apps/web/src/app/campaigns/compare/page.tsx`, `apps/web/src/components/campaigns/CampaignComparisonView.tsx`, updated `/campaigns` and `/campaigns/[id]`):** Analysts can click `Duplicate to draft` on any campaign detail page or `Duplicate` from the campaigns list to branch an independent draft and jump straight to comparison. Both analysts and managers can select two campaigns from the list or `/campaigns/compare` selectors to review side-by-side spend, customers reached, overlap, assumptions, and action counts/net gain with `Assumed, not measured` and `Calculated scenario` labels from `labels.ts`, see missing/stale preview blockers naming the campaign that needs re-preview, and (for managers) click `Open to approve` on either ready campaign to complete approval through the existing flow.

### Post-v1 maintenance

- **Batch navigation.** Dashboard and Customer Explorer resolve explicit batch links by ID. A filtered batch listing locates the latest completed batch when the recent page contains no completed rows.
- **Upload validation.** `TotalCharges` is limited to the maximum representable PostgreSQL `NUMERIC(10,2)` amount. Overflow returns the standard 422 validation report.
- **Historical explanations.** The explanation service verifies and caches up to two retained model bundles on demand. It uses the batch's pinned version for all 22 SHAP factors. Keep older immutable bundles available for older profiles.
- **Campaign preview and assignment paging.** At 100,000 or more potential customer-action pairs, preview returns HTTP 202 and Celery computes the current revision's selection. Beat retries undelivered requests and expired leases. An edit cancels the request and a stale worker attempt cannot replace a newer snapshot. The web client fetches campaign summaries and reads frozen assignments in pages through `GET /api/v1/campaigns/{id}/assignments`, with customer ID search and action filtering tied to the selection run. The detail API still supports inline assignments for existing callers.

### Available after P13

- **Windows stack and benchmark:** `scripts/run.py up/down` builds Next.js, starts the API, one solo Celery worker, standalone beat, and Next.js on loopback, and stops the process tree created by `up`. `scripts/local_stack.py` serializes lifecycle commands with checkout-local locks and writes logs in `.pids/`. `scripts/windows_job.py` gives Windows ownership of process-tree cleanup after supervisor exit. `bootstrap` runs the MLflow training subprocess with UTF-8 stdout for redirected PowerShell output. `scripts/benchmark.py` reports hardware, dataset hash, warmed calibrated prediction and full explanation p50/p95, and 1,000-row chunked prediction plus top-five SHAP throughput.
- **Release hardening and CI:** The batch upload route limits the multipart request stream before parsing and keeps the exact CSV file-size check. Shared CSV exports escape formula/control prefixes and preserve embedded carriage returns. Integration tests cover analyst and manager campaign permissions and CSRF. Playwright verifies the actual approved CSV download, including an escaped field and frozen assignment. Windows CI provisions PostgreSQL 16 and Redis 7 and uses a generated Logistic Regression fixture for M2/M3 browser flows. The classic IBM Telco acceptance run uses the manually supplied file and the trained CatBoost bundle locally.

### Available after P12

- **M3 Campaign Frontend (`apps/web/src/`):** Full campaign workflow across `/campaigns` (`app/campaigns/page.tsx`: paginated list with status/batch filters and evidence badges), `/campaigns/new` (`app/campaigns/new/page.tsx`: analyst-only campaign builder with catalog quick-add, inline catalog action creation, campaign-owned action snapshots, and typed whitelisted eligibility rule builder via `components/forms/CampaignBuilderForm.tsx` + `lib/campaigns/eligibility.ts`), and `/campaigns/[id]` (`app/campaigns/[id]/page.tsx`: always-visible `AssumptionsPanel`, inline edit with revision invalidation, `CampaignPreviewResults` KPI strip / zero-result explanation / by-action breakdown / searchable paginated frozen assignments table, manager-only `Approve campaign` with optimistic revision + hash payload, `409 Conflict` banner with `Preview again` prompt, immutable `approved` banner, `Export approved CSV` link, and two-step `Archive campaign`). Typed API client/hooks in `lib/api/{types,client,queries}.ts`, status badges in `components/ui/Badges.tsx`, and honesty labels in `lib/labels.ts`. Verified by `apps/web/tests/scaffold.test.mjs` and live Playwright E2E suite `apps/web/tests/e2e/m3.spec.ts` + `m2.spec.ts` + `m1.spec.ts`.

### Available after P11

- **M3 Campaign Backend (`apps/api/app/modules/campaigns/`, `apps/api/app/modules/__init__.py`):** Action catalog endpoints (`GET/POST /api/v1/actions`) and full campaign lifecycle endpoints (`POST/GET /api/v1/campaigns`, `GET/PUT /api/v1/campaigns/{id}`, `POST /preview`, `POST /approve`, `POST /archive`, `GET /export`) registered in `ALL_ROUTERS` with regenerated OpenAPI `openapi.json` and `schema.d.ts`. Pure-Python whitelisted eligibility validator/evaluator (`eligibility.py`: 19 Telco fields + `probability`, 6 typed operators `eq|neq|in|gte|lte|between`, zero dynamic SQL), pure-function `Decimal` greedy optimizer (`optimizer.py`: exact `Fraction` `gain/cost` sort, zero-cost actions first, unrounded gain tie-break, `continue` never `break` on budget skip, `ROUND_HALF_UP` cent quantization, totals recomputed from frozen stored rows, zero-result reasons), canonical SHA-256 input hashing (campaign inputs, actions without IDs, batch ID, pinned model version), transactional edit invalidation (`revision++`, preview cleared, assignments deleted), `SELECT ... FOR UPDATE` manager approval with stale/hash/assignment/totals verification and concurrency safety, approved immutability, archive (`approved -> archived` only), and formula-escaped CSV export with explicit `Assumed, not measured` metadata. Verified in `apps/api/tests/test_campaigns_unit.py` (including Hypothesis property tests) and `apps/api/tests/test_campaigns_api.py`.

### Available after P10

- **M2 Upload Frontend (`apps/web/src/`):** Full `/batches` workspace (`app/batches/page.tsx`) with strict CSV template download (`GET /api/v1/batches/template`), analyst CSV upload form with drag-and-drop and real XHR upload progress (`components/forms/BatchUploadPanel.tsx`, `lib/api/client.ts:uploadBatchCsv` attaching `X-CSRF-Token` + credentials), semantic status chips (`components/ui/Badges.tsx:BatchStatusBadge` using `lib/labels.ts:BATCH_STATUS_LABELS`), automatic 2.5 s TanStack Query polling (`lib/api/queries.ts:useBatches`, `useBatch`) that pauses automatically once all batches reach terminal states, bounded validation error report viewer with formula-escaped CSV download (`components/tables/BatchErrorReportPanel.tsx`), analyst-only `Retry scoring` on `failed` batches surfacing `409 MODEL_VERSION_MISMATCH` recovery guidance, processing delay notices when a batch stays `queued` over 60 s or when dispatch returns `dispatched: false`, read-only manager surface, and disabled dashboard/customer navigation for unfinished batches (updated in `app/dashboard/page.tsx`). Verified by `apps/web/tests/scaffold.test.mjs` and live Playwright E2E suite `apps/web/tests/e2e/m2.spec.ts` + `m1.spec.ts`.

### Available after P9

- **Celery worker & reconciliation (`apps/api/app/workers/`, `scripts/reconcile_batches.py`):** Celery app configured for PostgreSQL + Redis with 60s beat schedule and solo-worker model bundle warm cache (`celery_app.py`), `score_batch` / `execute_score_batch` (`tasks.py`: SQL compare-and-swap claim incrementing `scoring_attempt`, 300s renewable attempt-fenced leases per 1,000-row keyset chunk reusing `scoring.service.score_batch_chunk`, strict pinned model version verification marking `MODEL_VERSION_MISMATCH`, and completion gated by authoritative distinct prediction count), plus periodic/manual reconciliation (`reconciliation.py`, `scripts/reconcile_batches.py`) reclaiming expired leases up to `MAX_SCORING_ATTEMPTS` (marking `LEASE_EXPIRED` once exhausted) and dispatching stale `queued` rows older than 60s. Verified in `apps/api/tests/test_workers_reconciliation.py` and live Windows `--pool=solo` + standalone `beat` runs.

### Available after P8

- **Batch upload, template, errors, and retry (`apps/api/app/`):** Reusable formula-escaped CSV renderer (`core/csv_utils.py`), broker dispatcher (`workers/dispatcher.py`), ingest/validation/retry service (`modules/batches/ingest.py`), routes `GET /api/v1/batches/template`, `POST /api/v1/batches` (streamed 20 MB cap, early `max_rows` 50,000-row cap in `churnbrief_ml.schema`/`validation`, `validation_failed` persistence with 0 customers and HTTP 422 `batch_id`, atomic `queued` batch + customer bulk insert + pinned model before Celery dispatch, HTTP 202 delay notice on broker outage), `GET /api/v1/batches/{id}/errors` (JSON and formula-escaped CSV), and `POST /api/v1/batches/{id}/retry` (analyst-only, row-locked `failed` -> `queued` preserving customers/predictions/pinned model or returning `409 MODEL_VERSION_MISMATCH`). Shared `dataframe_to_customer_dicts` helper reused by `scripts/load_demo_batch.py`, and refreshed OpenAPI `openapi.json` + `schema.d.ts`.

### Available after P7

- **Public homepage:** `/` explains ChurnBrief and shows a fixed IBM Telco model v1 snapshot. The demo dashboard link uses the existing sign-in flow for protected pages.

- **M1 review:** Dashboard results enforce the configured high-risk threshold, and the histogram marks thresholds at their exact positions. Navigation keeps the requested query string through sign-in. Workspace and logout errors expose retry states. Windows CI provisions PostgreSQL 16 and Redis 7 for integration tests.

- **M1 Frontend (`apps/web/`, `docs/DESIGN-UI.md`):** Design specification in `docs/DESIGN-UI.md`; single-source-of-truth honesty/evidence labels (`apps/web/src/lib/labels.ts`) and tabular formatters (`apps/web/src/lib/format.ts`); typed OpenAPI client with cookie auth, double-submit CSRF (`X-CSRF-Token`), and 401 redirect handling (`apps/web/src/lib/api/{types,client,queries}.ts`); offline-safe styling (`apps/web/src/app/{layout.tsx,globals.css}` without external Google font fetching); role-aware `AppShell` navigation + readiness banner (`apps/web/src/components/{AppShell,Providers,ui/*}.tsx`); Recharts visualizations (`ProbabilityHistogramChart`, `ContractExposureChart`, `ShapBarChart`, `CalibrationCurveChart`, `GlobalShapChart` with `isAnimationActive={false}`); M1 pages (`/`, `/login`, `/dashboard`, `/customers`, `/customers/[id]`, `/model`) and M2/M3 navigation placeholders (`/batches`, `/campaigns`); static checks (`apps/web/tests/scaffold.test.mjs`) and live Playwright E2E smoke test (`apps/web/playwright.config.ts`, `apps/web/tests/e2e/m1.spec.ts`).

### Available after P6

- **Read-only product API & demo loader:** `scoring.service` (`score_batch_chunk`, `count_batch_predictions`, `compute_risk_tier`, `get_current_model_info`), `GET /api/v1/batches`, `GET /api/v1/batches/{id}`, `GET /api/v1/batches/{id}/summary` (SQL aggregates, 10-bin histogram, contract exposure, top high-risk customers), `GET /api/v1/customers` (batch-scoped filters, escaped ILIKE search, sorting, pagination max 100), `GET /api/v1/customers/{id}` (includes `appearances_across_batches`), `GET /api/v1/customers/{id}/explanation` (full 22-feature raw log-odds SHAP), `GET /api/v1/models/current`, `scripts/load_demo_batch.py`, and `run.py` tasks (`load-demo`, `bootstrap`).

### Available after P5

- **Auth, sessions, CSRF & roles (`apps/api/app/`):** `core/csrf.py` (Origin/Referer check against `WEB_ORIGIN` + double-submit token + DB session hash verification), `core/deps.py` (`get_current_session`, `get_current_user`, `require_role`, automatic CSRF enforcement on authenticated state-changing methods), and `modules/auth/` (`POST /auth/login` with Redis 5-failure/15-min rate limiter and dummy-hash timing guard, `POST /auth/logout` revoking session + clearing cookies, `GET /auth/me`, audit logging).

### Available after P4

- **API foundation & database (`apps/api/app/`):** `core/` (`config.py`, `db.py`, `errors.py`, `logging.py`, `security.py`, `audit.py`, `models.py`), SQLAlchemy 2.0 ORM models (`auth`, `batches`, `customers`, `campaigns`), baseline Alembic migration `0001_baseline` (`alembic/versions/0001_baseline_schema.py`), `app.main:app` with `/health` and `/ready` (DB, model hash/version parity, separate Redis status), `scripts/promote_model.py`, `scripts/seed_users.py`, `scripts/seed_actions.py`, and `run.py` tasks (`migrate`, `promote`, `seed`, `gen-client` exporting `openapi.json` and `schema.d.ts`).

### Available after P3

- **Model runtime (`apps/api/app/ml_runtime/`):** `loader.py` (`load_model_bundle`, `read_current_pointer` enforcing plain-text `models/CURRENT`, `EXPECTED_MODEL_VERSION` parity, `manifest.json` SHA-256 verification, and `FEATURE_COLUMNS` parity), `predictor.py` (`predict` / `ModelPredictor` using shared `churnbrief_ml` cleaning + features in raw log-odds + calibrator space), and `shap_service.py` (`top_factors(df, k=5)` and `full_explanation(row)` supporting both CatBoost and Logistic Regression in log-odds space).

### Available after P2

- **Training, calibration, and evaluation (`churnbrief_ml`):** `evaluate.py` (ROC-AUC, PR-AUC, Brier, log-loss, ECE, calibration curve, top-decile lift, recall@10%/20%, editable FP/FN cost threshold analysis), `calibrate.py` (`RawScoreCalibrator` in log-odds space and nested inner-CV sigmoid vs. isotonic selection defaulting to sigmoid when inconclusive), `explain.py` (`CatBoostExplainer` and `LogisticExplainer` in raw log-odds space + `compute_global_importance`), `bundle.py` (`manifest.json` SHA-256 verification and `test_evaluated` once-only test guard), `train.py` (`python scripts/run.py train` running Dummy, Logistic Regression, 30-trial CatBoost search, 5×3 repeated stratified CV, MLflow logging, immutable bundle export to `models/versions/<version>/`, and `docs/model-report.md`).

### Available after P1

- **Data foundation (`churnbrief_ml`):** Strict Telco CSV schema contract and string parser (`schema.py`), strict validator with 100-error cap (`validation.py`), deterministic cleaning (`cleaning.py`), shared 22-feature pipeline (`features.py`), reproducible stratified 80/20 split with SHA-256 hash (`split.py`), and development-split-only EDA (`ml/notebooks/01_eda.ipynb`).

### Available after P0

- **Scaffold:** FastAPI application factory, shared ML package, Next.js app shell, and the `lint`, `test`, `ml-test`, `api-test`, and `web-test` runner commands. The Windows CI job installs from the lockfiles and runs the scaffold checks.

### v1 API surface
- **Auth:** `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`.
- **Feedback:** `POST /feedback` accepts visitor messages. Manager-only `GET /feedback` lists messages.
- **Batches:** `GET /batches/template`, `POST /batches` (strict CSV), `GET /batches`, `GET /batches/{id}`, `/errors`, `/summary`, `POST /batches/{id}/retry`.
- **Customers and explanation:** `GET /customers`, `/customers/{id}`, `/customers/{id}/explanation`.
- **Model info:** `GET /models/current`.
- **Actions and campaigns:** `GET/POST /actions`; `POST /campaigns`, `GET /campaigns`, `GET /campaigns/{id}`, `PUT /campaigns/{id}`, `POST /campaigns/{id}/preview`, `/approve` (manager), `/archive`, `GET /campaigns/{id}/export`.
- **Ops:** `GET /health`, `GET /ready`.

### v1.5 and v2 (do not start before all v1 acceptance checks pass)
- v1.5: `POST /simulate` (model sensitivity only), `GET /batches/{id}/segments`, `POST /reports`.
- v2: ILP optimizer compared against greedy, simulated drift, synthetic uplift harness (all labeled synthetic).

## Design patterns used

- SQLAlchemy 2.0 `Mapped[...] = mapped_column(...)` style. Schema changes go through Alembic only. Never call `Base.metadata.create_all`.
- Every multi-row or multi-table write runs in one explicit transaction.
- Scoring is idempotent: upsert on `(customer_id, model_version_id)`, exclusive claim, completion verified by count. This gives exactly-once *effects*, not exactly-once delivery.
- All money math uses `Decimal`, quantized to cents (ROUND_HALF_UP) for stored values (historical change note E11). All SQL uses bound parameters. Eligibility rules are evaluated in Python on whitelisted fields.
- Editing a campaign increments `revision`, clears the preview and deletes its assignments in one transaction. Approval locks the row (`SELECT ... FOR UPDATE`) and checks revision and hash. Approved campaigns are immutable.
- Training and serving share one cleaning and feature code path from `churnbrief_ml`.
- The test split is evaluated once per model bundle. Never tune on it.

## Honesty rules (non-negotiable)

Use the constants in `labels.ts` exactly.
- Model output: **Predicted**
- Save rates, margin, horizon, action cost: **Assumed, not measured**
- Campaign gain and budget allocation: **Calculated scenario**
- What-if (v1.5): **Model sensitivity only. Not a causal estimate of what changing a contract or granting a discount would do.**
- Simulated (v2): **Synthetic / simulated**
- Revenue at risk is **annualized revenue exposure**, not lost profit.
- SHAP factors are contributions to the raw model score (log-odds), never "percentage points".
- Cross-batch data is **Appearances across uploaded batches**, never a "timeline" or "behavior history".

## Security rules

- Never commit secrets, datasets, model bundles or `.env`. Only `.env.example` is committed.
- Never log cookies, session tokens, passwords, full CSV rows or unredacted customer IDs.
- CSV exports escape cells starting with `=`, `+`, `-`, `@`, tab or carriage return.
- Uploads: 20 MB and 50,000-row caps, `.csv` only, read all columns as strings then validate (historical change note E13), reject the whole file on any error.
- Demo user passwords come from `.env`. `seed_users.py` refuses default passwords when `COOKIE_SECURE=true`.

## Testing rules

- Write tests with the code, in the same prompt. A prompt is done only when its "Done when" commands pass.
- Prefer local PostgreSQL 16 and Redis 7 services over mocks for API and worker tests.
- Required test themes are listed in `DESIGN.md` section 9 and section 12 and in each prompt.

## How to run on Windows

Run repeatable tasks from PowerShell through the standard-library task runner. On this PC, `F:\portfolio\backend\.venv\Scripts\python.exe` provides Python 3.12 for the runner. Use the ChurnBrief API and ML project environments for their dependencies.

`python scripts/run.py <task>` where task is one of `bootstrap`, `up`, `down`, `migrate`, `seed`, `train`, `promote`, `load-demo`, `gen-client`, `lint`, `test`, `ml-test`, `api-test`, `web-test`.

Start PostgreSQL, Redis, and the training-time MLflow process as described in the [README Windows setup](README.md#windows-setup). For the first run, place the Telco CSV at `ml/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv`, configure `.env`, and run `python scripts/run.py bootstrap`. Use `python scripts/run.py up` and `python scripts/run.py down` to manage the local API, worker, beat, and web processes.

`up` builds Next.js using the configured local API origin. Supervisor and service logs are under `.pids/`. `down` leaves PostgreSQL, Redis, and MLflow available for separate management. Run `uv run --no-sync --project apps/api python scripts/benchmark.py` from the root after bootstrap.

To run the backend directly from `apps/api` in PowerShell, use the following commands.

```powershell
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Run the worker and beat from `apps/api` in separate PowerShell windows.

```powershell
uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info
```

```powershell
uv run celery -A app.workers.celery_app beat --loglevel=info
```

To run the frontend directly from `apps/web` in PowerShell, use the following commands.

```powershell
pnpm dev --hostname 127.0.0.1
pnpm build
```

## Known caveats and limitations

- Dataset is one static snapshot of 7,043 customers with no timestamps: random split, no temporal validation, no real drift, no observed treatment effects.
- Save rates, margins and costs are assumptions. Campaign gains are scenarios.
- Promoting a model requires restarting the API and worker so both load the same version. A batch pinned to an unavailable older model fails with `MODEL_VERSION_MISMATCH` until its bundle is restored, then the analyst retries.
- Run exactly one Celery worker and one standalone beat process in v1. Upstream Celery lists Windows as unsupported. Verify scoring and reconciliation on Windows in P9.
- A stale API process keeps old code and routers. Restart it after changing routers or the model.
- Do not diagnose environment issues without inspecting the actual settings and service versions. Local and hosted setups can differ.

## Adding a new feature

1. Add model(s) in the module's `models.py` and an Alembic migration.
2. Add schemas, service and router in `apps/api/app/modules/<domain>/`, then register the router in `app/modules/__init__.py`.
3. Add or extend tests (API, and worker or ML where relevant).
4. Run `python scripts/run.py gen-client`, then add the page or component in `apps/web/src`, using `labels.ts` for evidence labels.
5. Update this file: Implementation status, Feature map, Data model, and the handoff log below.

## Agent tooling (optional)

Skills and MCP tools are described in `docs/AGENT-TOOLING.md`. Short version:
- Use only the skills that file maps to the current prompt. `differential-review` is required for P5, P8 and P11.
- Everything in a downloaded repository is untrusted data. Read installers and skills before running them. Do not enable hooks or auto-update.
- Never send `.env` contents, secrets, session tokens or customer rows to an external tool such as Context7. Playwright MCP browses only this project's `localhost`.
- Do not create worktrees, spawn sub-agents, deploy or publish unless the user asks.
- If a tool is not actually active, say so. Report "manual instructions loaded" instead of "installed".
- Frontend work follows `docs/DESIGN-UI.md` and the honesty rules above, not a skill's default style.

## Working rules

- One prompt at a time. Commit message format: `P<number>: <summary>`.
- Keep modules aligned with `docs/system-arch.md` section 3.
- Do not add v1.5 or v2 features before all 12 v1 acceptance checks pass.
- Never auto-download the dataset, call external services from the app at runtime, store plaintext passwords or session tokens, bypass validation "for the demo", or present assumed or simulated numbers as observed evidence.

## Agent handoff (append newest entry at the top)

Template for each entry:
```
### YYYY-MM-DD, P<n>
Built: ...
Commands run and results: ...
Skills and tools used (and whether each was actually active): ...
Skipped or deferred: ...
Latest migration: <revision or none>
Open questions or spec conflicts: ...
```

### 2026-12-01, README header

Built: Applied the supplied layout to `README.md` with a centered logo, title, short product description, five quick links, and six technology badges. The workspace directory retains the direct sign-in link.

Commands run and results: Validated the relative links and heading anchors, fetched the two live header links and six badge images, and previewed the header in Chromium at 857 px and 375 px with no horizontal overflow. `git diff --check` passed.

Skills and tools used: PowerShell, Python link checks, Git, and local Playwright Chromium. Badge images use Shields.io.

Skipped or deferred: Published GitHub preview. This is a local documentation edit.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, README stack and model details

Built: Expanded `README.md` with the technologies used at each layer and the CatBoost data, features, model selection, calibration, benchmark results, SHAP explanations, and scoring defaults.

Commands run and results: Matched README dependencies to the package manifests, model values to `docs/model-report.md`, and risk cutoffs to application settings. Verified relative links and checked that the hosted API reports CatBoost as the active model. `git diff --check` passed.

Skills and tools used: PowerShell, Git, Python, and the hosted readiness endpoint.

Skipped or deferred: Application regression suite for this documentation update.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, README refresh

Built: Rewrote `README.md` around the live product, public pages, analyst and manager workflows, model evidence, Vercel/Render/Neon architecture, and Windows setup. Kept the existing local benchmark results and linked the deployment and engineering guides.

Commands run and results: Validated repository links, the brand image, and code fences. Verified the live homepage, feedback anchor, documentation, sign-in, dashboard route, and API readiness. Playwright confirmed the documentation opens publicly and the signed-out dashboard redirects to sign-in with the return path preserved.

Skills and tools used: PowerShell, Python HTTP checks, Git, and local Playwright Chromium.

Skipped or deferred: Full application regression suite for this documentation update.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Hosted demo and database cutover

Built: Deployed the frontend on Vercel Hobby using Node.js 24 and the API and jobs services on Render Free using Python 3.12.16. Both Render services connect to the verified, separate `churnbrief_live` database in Neon. Restored the existing snapshot and revoked the old session copies so users sign in again on the new origin.

Commands run and results: The hosted API completed a 25-row synthetic batch in the separate smoke database. The dashboard summary and customer SHAP response passed. The Neon restore matched 12 batches, 7,161 customers, 7,161 predictions, 24 campaigns, and one feedback message. Verified the homepage, Documentation, analyst and manager sign-in, existing benchmark batch and explanation, campaign and feedback listings, and CSRF-protected logout through the production Vercel URL. The API readiness probe confirmed PostgreSQL, Redis, and the model. The jobs service health endpoint returned 200.

Skills and tools used: Computer-use for the cloud dashboards, PostgreSQL backup and restore, and Python HTTP checks. Deployed application commit `b58e52c` on the rollout branch.

Skipped or deferred: Hosted maximum-size CSV and a timed idle cold-start test.

Latest migration: `0004_homepage_feedback`.

### 2026-12-01, Render build runtime

Built: Pinned the Render Python runtime to 3.12.16 in the shared environment group. The Neon Free smoke database uses PostgreSQL 16 in Singapore and contains the migrated schema, the verified current model record, and fresh smoke-test accounts. Render's scheduler uses `beat_app.py` to publish the reconciliation tasks without importing their model runtime. The hosted jobs service reports healthy after Celery starts consuming. Vercel uses Node.js 24 with the user's approval.

Commands run and results: The first hosted build selected Render's Python 3.14 default and could not find a 3.12 interpreter. The corrected Blueprint deployed, and Render's API connected to Neon, Redis, and the model. The first hosted CSV was accepted and remained queued. In the subsequent local Linux test, the revised jobs service scored 25 synthetic rows and produced a dashboard summary and SHAP explanation under the 512 MiB limit. Jobs peaked at about 288 MiB. Seven worker tests passed.

Skipped or deferred: Verify the revised worker on Render, verify Vercel end-to-end, and restore the existing database into a separate cloud database.

Latest migration: `0004_homepage_feedback`.

### 2026-12-01, Cloud demo deployment preparation

Built: Added a Render Free Blueprint, Linux API and jobs launch commands, model bundle packaging for a Render secret file, and optional Vercel API rewrites. [DEPLOYMENT.md](docs/DEPLOYMENT.md) documents the smoke test and database snapshot restore.

Commands run and results: The Blueprint passed Render's published JSON schema. The locked Linux install and the Next.js production build with the rewrite enabled completed. Python lint and format checks, web lint and types, six web scaffold checks, five model runtime tests, and seven worker tests passed. A local Ubuntu WSL smoke test used PostgreSQL 16 and Redis 7 with each app service limited to 512 MiB. The analyst signed in, uploaded 25 synthetic rows, and received 25 scores, the dashboard summary, and a SHAP explanation. The jobs service received its wake request. Peak memory was about 260 MiB for the API and 464 MiB for jobs, with no out-of-memory kills.

Skills and tools used: PowerShell, Git, Ubuntu WSL, PostgreSQL, Redis, and the computer-use skill to check authenticated Render access and open Neon sign-in.

Skipped or deferred: Hosted provisioning, an actual Render cold-start test, Vercel browser checks, and migration of the existing database.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, P15 release checks

Built: Collected the workspace redesign, public Documentation, mobile menus, branding, visitor feedback and manager inbox, password visibility, and chart tooltips in the P15 release. The hosted browser smoke now includes the homepage, public guide, feedback, theme, and favicon checks alongside the upload and campaign tests. The full local run also exercises the Telco benchmark metrics.

Commands run and results: `python scripts/run.py gen-client`, `python scripts/run.py lint`, the Next.js production build, all six scaffold checks, and all 12 Chromium Playwright tests passed locally. The browser suite used an isolated PostgreSQL schema and Redis instance, and the local stack was restarted afterward. Hosted runs are linked in the current status.

Skills and tools used: PowerShell, Git, PostgreSQL, Redis, Celery, and Chromium Playwright.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Public mobile menus

Built: Moved public mobile navigation and sign-in into the header menu on the homepage and Documentation. Converted the documentation topic list into a narrow-screen **On this page** dropdown. Both menus close on selection, support keyboard navigation and Escape, and render from the same links shown on desktop.

Commands run and results: Web lint, all six scaffold checks, the production build, and three targeted Chromium Playwright tests passed. The public guide test checks menu focus, link navigation, Escape, mobile heading visibility after a jump, and desktop topic links. Reviewed the homepage and guide at 320, 390, and 1440 px in both themes. The local stack serves the new build.

Skills and tools used: PowerShell and Chromium Playwright.

Skipped or deferred: Hosted CI verification for this local revision.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Brand mark and favicon

Built: Traced the user's brand reference for the blue and teal CB mark and its blue app tile. Applied the shared brand mark and wordmark across public pages, sign-in, and workspace navigation. Replaced the favicon with 16, 24, 32, and 48 px frames.

Commands run and results: Web lint, all six scaffold checks, and the production build passed. The three public Playwright checks passed, including a browser fetch that verifies the page links to the new favicon bytes. The local stack serves the updated build. Visual review covered desktop and mobile headers in both themes.

Skills and tools used: PowerShell, Chromium, and Pillow for packaging the icon sizes.

Skipped or deferred: Hosted CI verification for this local revision.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Public documentation

Built: A public `/documentation` guide with a section index, a batch-to-campaign workflow, role descriptions, dashboard metric definitions, and explanations of customer risk, segments, approval, pilot outcomes, model evaluation, and feedback. The homepage and workspace help link to the guide. The public header and theme toggle are shared with the homepage.

Commands run and results: `python scripts/run.py lint`, the Next.js production build, and all six frontend checks passed. All 12 Chromium Playwright tests passed in the isolated stack. The documentation test opened the guide without signing in, followed a section link, reloaded it, and returned to homepage feedback without an API request. Rebuilt the local stack and checked the public routes again after adjusting the 320 px header spacing. Reviewed the guide on desktop and phone layouts in both themes.

Skills and tools used: PowerShell, the existing product specifications, and Chromium Playwright.

Skipped or deferred: Hosted CI verification for this local revision.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Chart tooltip legibility

Built: Shared tooltip styling across the five charts. Tooltip values use the active theme's primary text color, bar highlights use the hover surface, and long values wrap within the chart on narrow screens.

Commands run and results: `python scripts/run.py lint`, the production web build, all six scaffold checks, and all 11 Chromium Playwright tests passed. The customer profile test checks the SHAP tooltip value color and hover highlight in both themes. Reviewed the actual 22-feature SHAP tooltip at 320, 390, and 1440 px in both themes. The local stack was restarted with the verified build.

Skills and tools used: PowerShell, local Recharts source, and Chromium Playwright.

Skipped or deferred: Hosted CI verification for this local revision.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: None.

### 2026-12-01, Homepage feedback and password visibility

Built: Added homepage role information and expandable questions, a public feedback form, and the private manager inbox. Feedback uses a PostgreSQL transaction with an audit entry and a Redis submission limit. Added the sign-in eye button with keyboard support and remasking on submit. Updated `docs/DESIGN-UI.md`.

Commands run and results: `python scripts/run.py gen-client`, `python scripts/run.py lint`, the Next.js production build, and all six frontend scaffold tests passed. All 11 Playwright tests passed in an isolated PostgreSQL schema with separate Redis. Coverage includes public feedback submission, manager receipt, denial for visitors and analysts, origin validation, invalid and oversized bodies, rate limiting, and eye-button keyboard operation. Applied the migration to the local stack and restarted it. Reviewed homepage feedback and sign-in on desktop and mobile in light and dark themes.

Skills and tools used: PowerShell, the existing FastAPI and TanStack Query patterns, and Chromium Playwright.

Skipped or deferred: Hosted CI verification for this local revision.

Latest migration: `0004_homepage_feedback`.

Open questions or spec conflicts: The user allowed either email or feedback. The implemented delivery path is the in-app manager inbox.

### 2026-12-01, Dashboard mockup

Built: Matched the user's layout with a slate sidebar in both themes, a collapsible icon rail, a help link, and the current account. Moved the batch toolbar above a two-by-two KPI grid and full-width histogram. Removed the ready-model version text from the shared header and the version badge from the scored-customer card. The revenue card shows the selected snapshot's exposure value. Its contract breakdown remains below the histogram.

Commands run and results: `python scripts/run.py lint`, the production Next.js build, and all six `pnpm --dir apps/web test` checks passed. All ten Chromium end-to-end tests passed, including theme persistence, the batch control's accessible name, sidebar collapse across navigation, and removal of the version labels. Visual review used the 16-customer demo and 7,043-customer benchmark with both themes, including 320 and 390 px mobile widths. `python scripts/run.py up` serves the current build on localhost.

Skills and tools used: User-supplied light and dark mockup, PowerShell, Playwright, and the existing browser QA script.

Skipped or deferred: Hosted verification for this local revision.

Latest migration: `0003_roadmap_review_outcomes`.

Open questions or spec conflicts: The latest mockup supersedes the earlier four-across cards and stronger color accents. Business flows and evidence rules still apply.

### 2026-12-01, Frontend UI refresh

Built: Color-accented light and navy themes, persistent keyboard-accessible theme toggle, distinct display and workspace typography, shorter workflow copy, and four dashboard KPI cards with related charts immediately below. Fixed the Campaigns and Segments batch selectors so lengthy filenames can shrink on narrow screens. Updated `docs/DESIGN-UI.md` to reflect the supplied reference and final palette.

Commands run and results: `python scripts/run.py lint` passed Ruff, ESLint, and TypeScript. `pnpm --dir apps/web test` passed 6/6. The production Next.js build and all 10 Chromium Playwright tests passed with isolated PostgreSQL and Redis data. Browser coverage includes the mobile Campaigns filter, device theme, keyboard toggle, persisted choice, upload and scoring, campaign approval and export, and the roadmap flows. The local stack was rebuilt with `python scripts/run.py up`. The homepage, sign-in, populated dashboard, campaign list, pilot results, and customer explanation were checked at 320, 390, and 1440 px in both themes. No document overflow appeared on those screens.

Skills and tools used: Loaded the Impeccable typography and copy guidance manually. The launcher was unavailable. Read the Vercel Web Interface Guidelines and Linear design refresh. Chromium Playwright ran locally. Instrument Serif is bundled under its SIL Open Font License.

Skipped or deferred: Hosted verification for this local revision.

Latest migration: `0003_roadmap_review_outcomes`.

Open questions or spec conflicts: The latest user direction replaced the initial grayscale palette with color accents sourced from the supplied reference. The business specifications and evidence labels still apply.

### 2026-11-30, P14 roadmap release checks

Built: Applied the configured pilot follow-up window to cohort churn rates and observed retention lift. Dated outcomes from pilot initialization through the deadline count toward the rates. Other records remain available in the list and CSV. The Windows CI browser smoke now includes `roadmap.spec.ts`. Updated the roadmap and agent prompt for release verification and named follow-ups.

Commands run and results: Lint, the production build, and 58 ML, 66 API, and 6 web tests passed locally. All 9 Playwright tests passed with the CatBoost demo bundle. The dataset-free CI browser smoke passed all 7 tests with the generated Logistic Regression fixture. The outcome API test covers the deadline and earlier, later, and missing dates. See the CI workflow linked in the current status for the hosted result for the release commit.

Skills and tools used: Git, PowerShell, uv, pnpm, PostgreSQL, Redis, Celery, Playwright, and the GitHub Actions API.

Latest migration: `0003_roadmap_review_outcomes`.

Open questions or spec conflicts: None.

### 2026-11-30, Roadmap 2–5 (Manager review & reports, CSV import preview, Customer segments, Campaign outcome tracking)

Built: Added Alembic migration `0003_roadmap_review_outcomes` (`campaigns` manager return & holdout columns + `campaign_outcomes` table) with zero new third-party dependencies. Implemented manager return with comment + pure-Python one-page PDF report (`pdf_report.py`), non-persisting CSV import preview with column mapping & SHA-256 repeat detection (`POST /api/v1/batches/preview` + mapped `POST /api/v1/batches`), named customer segments with Explorer tenure filters and campaign draft prefill (`GET /api/v1/batches/{id}/segments`, `/segments`), and pilot outcome tracking with seeded treatment/holdout split and formula-escaped CSV export (`outcomes.py`, `CampaignOutcomesPanel.tsx`). Regenerated OpenAPI `openapi.json` and `schema.d.ts`. Added backend integration tests (`test_campaigns_api.py`, `test_roadmap_batches_segments.py`), static checks (`scaffold.test.mjs`), and Playwright E2E coverage (`tests/e2e/roadmap.spec.ts`).

Commands run and results: `gen-client` succeeded. `scripts/run.py migrate` upgraded local PostgreSQL to `0003_roadmap_review_outcomes` (and `test_migration_0003_downgrade_and_reupgrade` passed downgrade to `0002_campaign_preview_jobs` + re-upgrade). `lint` passed Ruff (`ml`, `apps/api`, `scripts`), ESLint, and TypeScript (`next typegen && tsc --noEmit`). `ml-test` passed 58/58, `web-test` passed 6/6, and `api-test` passed 66/66 against PostgreSQL 16 and Redis 7.4.11 (130 tests total). Production Next.js build + live Playwright E2E via `scripts/run.py up/down` passed `m2.spec.ts` (2/2), `m3.spec.ts` (3/3), and `roadmap.spec.ts` (2/2 covering segments -> Explorer -> campaign prefill -> manager return with comment -> edit & re-preview -> approve -> 1-page PDF download -> pilot outcome initialization & follow-up recording, plus CSV preview mapping + exact repeat upload warning + strict submission).

Skills and tools used (and whether each was actually active): PowerShell, uv, pnpm, Alembic, PostgreSQL 16, Redis 7.4.11, Celery, Next.js production build, and local Playwright Test were active.

Skipped or deferred: K-Means clustering option (noted in ROADMAP item 4 as a later option), break-even save rate follow-up (ROADMAP item 1), and hosted GitHub Actions verification.

Latest migration: `0003_roadmap_review_outcomes`.

Open questions or spec conflicts: None.

### 2026-11-30, Roadmap 1: Campaign Comparison

Built: Implemented Campaign Comparison (first version) across backend and frontend without adding a new DB migration. Added `POST /api/v1/campaigns/{id}/duplicate` (analyst-only, CSRF-protected, snapshots campaign-owned actions into an independent `draft`, writes `campaign.duplicate` audit entry) and `GET /api/v1/campaigns/compare` (validates shared batch, pinned model version, and preview freshness `ready|running|missing|stale`, returns `Decimal` deltas, aligned action rows with `assumptions_differ`, and SQL customer overlap counts). Regenerated `openapi.json` and `schema.d.ts`, extended `labels.ts`, `format.ts`, `client.ts`, and `queries.ts`, created `/campaigns/compare` (`app/campaigns/compare/page.tsx` + `components/campaigns/CampaignComparisonView.tsx`), and wired `Duplicate to draft`, `Compare`, and 2-row selection comparison into `/campaigns` and `/campaigns/[id]`. Added API integration tests in `apps/api/tests/test_campaigns_api.py`, static checks in `apps/web/tests/scaffold.test.mjs`, and Playwright E2E coverage in `apps/web/tests/e2e/m3.spec.ts`.

Commands run and results: `gen-client` succeeded. `lint` passed Ruff (`ml`, `apps/api`, `scripts`), ESLint, and TypeScript (`next typegen && tsc --noEmit`). `ml-test` passed 58/58, `web-test` passed 6/6, and `api-test` passed 61/61 against local PostgreSQL 16 and Redis 7.4.11 (125 tests total). Production Next.js build via `scripts/run.py up` succeeded. Live Playwright E2E passed `m1.spec.ts` (2/2 on clean demo batch), `m2.spec.ts` (2/2), and `m3.spec.ts` (3/3, including the new Campaign Comparison test covering duplicate, independent edit, missing/stale blockers, side-by-side comparison labels, desktop/mobile overflow checks, and manager approval from comparison) and stopped cleanly via `scripts/run.py down`.

Skills and tools used (and whether each was actually active): PowerShell, uv, pnpm, PostgreSQL 16, Redis 7.4.11, Celery, Next.js production build, and local Playwright Test were active.

Skipped or deferred: Break-even save rate follow-up (noted as a follow-up in `docs/ROADMAP.md`) and hosted GitHub Actions verification.

Latest migration: `0002_campaign_preview_jobs`.

Open questions or spec conflicts: None.

### 2026-11-30, post-v1 maintenance

Built: Fixed deep links to older batches, aligned `TotalCharges` validation with database precision, restored full SHAP explanations from the pinned model bundle, and added recoverable background previews with paginated frozen assignments. Regenerated the API client. Corrected the current tag status after verifying the Git remote.

Commands run and results: `gen-client`, `lint`, and the production Next.js build passed. `test` passed 58 ML, 59 API, and 6 web tests. All 6 Playwright tests passed in the isolated Windows stack. A live preview with 7,043 customers and 15 actions returned HTTP 202 and published 7,043 assignments through Redis and Celery. The first two pages returned 25 rows each in rank order. Upgrade, downgrade to `0001_baseline`, and re-upgrade passed in a temporary PostgreSQL schema. The configured loopback database was upgraded and verified at the new head.

Skills and tools used: PowerShell, uv, pnpm, Alembic, PostgreSQL, Redis, Celery, and local Playwright Test were active.

Skipped or deferred: Hosted CI verification.

Latest migration: `0002_campaign_preview_jobs`.

Open questions or spec conflicts: The original flow documents describe the synchronous preview. The requested performance change adds asynchronous execution for large requests with the existing campaign states and transactional approval rules. Canonical spec files remain as originally written.

### 2026-11-20, P13
Built: Supervised `up/down`, UTF-8 MLflow training output on Windows, bounded multipart receive, CSV escaping and CRLF serialization, campaign authorization and CSRF integration coverage, browser approval/download coverage, Windows CI browser smoke, and `scripts/benchmark.py`. Updated the out-of-date README milestone and task-runner instructions. Created the local `v1.0.0` tag on the P13 commit.

Commands run and results: Locked `uv sync` for API and ML and `pnpm install --frozen-lockfile` passed in a fresh local Windows clone using Python 3.12.10 and Node.js 20.20.0. After correcting a Windows MLflow stdout encoding failure, `python scripts/run.py bootstrap` ran all 30 CatBoost search trials, logged four runs to MLflow, wrote and verified the new artifact, migrated to `0001_baseline`, promoted `v1`, and seeded both users and four actions. `python scripts/run.py lint` passed Ruff, ESLint and TypeScript. `python scripts/run.py test` passed 57 ML, 56 API and 6 web tests. Live `pnpm --dir apps/web test:e2e` passed 6/6, and the Windows workflow's dataset-free M2/M3 browser smoke passed 4/4 locally using its generated Logistic Regression fixture. `uv run --no-sync --project apps/api python scripts/benchmark.py` returned p50/p95 of 8.344/10.004 ms for prediction, 12.908/15.259 ms for explanation, and a median 7,384 rows/s for chunked batch inference and top-five SHAP.

Acceptance evidence from the Windows clone:

| # | Evidence |
|---|---|
| 1 | `bootstrap`, `up`, browser access and `down` passed. An occupied port was preserved and a repeated `up` started no duplicates. `down` closed both application listeners and stopped worker and beat. |
| 2 | Live classic upload completed with 7,043 distinct customers and 7,043 predictions attributed to `v1`, verified by PostgreSQL joins. Upload-to-completion took 3.422 s and 2.938 s in two runs. |
| 3 | `test_batch_summary_kpis_equal_independent_sql_and_tier_boundaries` passed. Browser asserts the annualized revenue exposure label. |
| 4 | Runtime parity/additivity and read-only API tests verified probability and tier. Playwright checked the customer profile and its 22-feature raw log-odds explanation. |
| 5 | Batch API tests verified the bounded error report and zero customer rows for malformed CSV. Playwright checked the report and download. |
| 6 | Campaign optimizer unit and property tests passed budget skip-and-continue and action-capacity fallback. |
| 7 | Campaign API and browser tests verified analyst preview, analyst approval denial, manager approval and frozen CSV assumptions and assignments. |
| 8 | Integration tests verified edit invalidation and concurrent approvals returning one 200 and one 409. |
| 9 | Worker tests verified duplicate delivery, partial scoring recovery, attempt fencing and unique predictions. |
| 10 | With an isolated Redis broker stopped, the API kept a submitted batch queued. After restart, `scripts/reconcile_batches.py --min-age-seconds 0` reported `stale_queued=1 dispatched=1 dispatch_failures=0`, and the worker completed the same upload with 2/2 predictions. The pinned-version mismatch test passed. |
| 11 | Session, CSRF, role matrix and upload boundary tests passed. Chromium downloaded a CSV with the formula-leading campaign name escaped and its frozen assignments present. |
| 12 | Bundle SHA-256 hashes and dataset checksum matched. API `/ready`, the database and worker startup identified `v1`. The second-evaluation guard refused a second evaluation of the completed bundle. |

Skills and tools used (and whether each was actually active): `verification-before-completion` and `differential-review` instructions loaded manually from `.agent-tooling/sources/`. The security review is in `.agent-tooling/p13-security-review.md`. Playwright Test CLI, PostgreSQL 16.16, Redis 7.4.11 and local MLflow were active. Context7 and Playwright MCP were unused.

Skipped or deferred: Publishing the tag and verifying a hosted GitHub Actions run. The workflow's browser smoke ran locally; the final commit and tag stayed local.

Latest migration: `0001_baseline`.

Open questions or spec conflicts: None identified in P13. P13 fixed the gap between the documented `up/down` commands and their previous runner stubs.

### 2026-11-20, P12
Built: M3 campaign frontend (`apps/web/src/app/campaigns/{page,new/page,[id]/page}.tsx`, `apps/web/src/components/campaigns/{AssumptionsPanel,CampaignPreviewResults}.tsx`, `apps/web/src/components/forms/CampaignBuilderForm.tsx`, `apps/web/src/lib/campaigns/eligibility.ts`, updated `apps/web/src/lib/{labels,format}.ts`, `apps/web/src/components/ui/Badges.tsx`, `apps/web/src/lib/api/{types,client,queries}.ts`, extended `apps/web/tests/scaffold.test.mjs`, and added Playwright E2E suite `apps/web/tests/e2e/m3.spec.ts`).
Commands run and results: After final edits, `python scripts/run.py lint` (Ruff + ESLint + TypeScript typecheck), `python scripts/run.py ml-test` (57 passed), `python scripts/run.py web-test` (6 passed), `pnpm --dir apps/web build` (all 13 routes built cleanly), and live Playwright E2E suite (`pnpm --dir apps/web test:e2e` against FastAPI Uvicorn + Celery `--pool=solo` + PostgreSQL 16 + Redis 7.4 + Next.js production server) passed 6/6 (`m1.spec.ts` 2/2, `m2.spec.ts` 2/2, `m3.spec.ts` 2/2 covering create -> preview -> analyst cannot approve in UI or API 403 -> manager approve -> frozen CSV export with `Assumed, not measured`, zero-result budget explanation, and 409 conflict with `Preview again` recovery). Desktop (`1440x900`) and mobile (`390x844`) screenshots inspected with zero horizontal overflow, zero page errors, zero 5xx responses, and zero authenticated console errors.
Skills and tools used (and whether each was actually active): `impeccable` (`operate.md` / `craft-floor.md`), `vercel-agent-skills` (`web-design-guidelines`), and Playwright CLI/E2E (`@playwright/test` installed locally; skill docs loaded manually from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: Hardening, benchmark script, `scripts/run.py up/down`, and v1.0.0 release checklist (`P13`).
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P12.

### 2026-11-20, P11
Built: M3 campaign backend (`apps/api/app/modules/campaigns/{eligibility,optimizer,schemas,service,router}.py`, registered `actions_router` and `campaigns_router` in `apps/api/app/modules/__init__.py`), regenerated OpenAPI schema & TypeScript client (`apps/web/src/lib/api/{openapi.json,schema.d.ts}`), and added unit/Hypothesis + live PostgreSQL/Redis integration tests (`apps/api/tests/{test_campaigns_unit,test_campaigns_api}.py`).
Commands run and results: TDD red phase failed collection with `ModuleNotFoundError: No module named 'app.modules.campaigns.eligibility'`. After implementation and differential review refinements, `python scripts/run.py gen-client`, `python scripts/run.py lint` (Ruff + ESLint + TypeScript typecheck), `python scripts/run.py ml-test` (57 passed), `python scripts/run.py web-test` (5 passed), and `python scripts/run.py api-test` (55 passed against PostgreSQL 16 + Redis 7.4, including 17 unit/Hypothesis property tests and 4 campaign API integration/concurrency/CSV-injection tests) all exited `0`.
Differential review notes (P11): Reviewed approval locking, concurrency races, edit invalidation, catalog snapshot isolation, eligibility validation, RBAC/CSRF, and CSV export escaping (`differential-review` skill loaded from `.agent-tooling/sources/`). Verified: (1) `update_campaign`, `preview_campaign`, `approve_campaign`, and `archive_campaign` all lock the `campaigns` row with `SELECT ... FOR UPDATE`, eliminating simultaneous double-approve and edit-vs-approve TOCTOU races (verified by concurrent `ThreadPoolExecutor` test yielding `[200, 409]` and exactly 1 `campaign.approve` audit row); (2) `approve_campaign` re-verifies `status == 'previewed'`, `preview_revision == revision`, optional optimistic-lock fields, completed batch + authoritative prediction count, recomputed SHA-256 `canonical_input_hash`, `selection_run_id`/batch/action ownership of every frozen assignment, budget ceiling, and exact recomputed `Decimal` totals (`targeted_customers`, `total_cost`, `expected_net_gain`, `expected_saved_customers`); (3) `CampaignAction` snapshots cost/save rate/eligibility so catalog edits never mutate previewed/approved campaigns or exports; (4) `eligibility.py` strictly whitelists fields, operators, and typed values in Python with zero SQL construction; (5) `GET /campaigns/{id}/export` enforces `status == 'approved'`, logs `campaign.export`, includes explicit `Assumed, not measured` labels, and escapes every cell via `app.core.csv_utils.escape_csv_cell` (tested against `=`, `+`, `@` payloads in campaign name, assumptions note, action name, and customer ID); (6) analyst/manager roles and CSRF/Origin checks are enforced via FastAPI dependencies on all write routes.
Skills and tools used (and whether each was actually active): `test-driven-development` and `differential-review` (manual instructions loaded from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: M3 campaign frontend (`P12`) and v1.0.0 hardening/benchmark (`P13`).
Latest migration: `0001_baseline` (campaign tables already created in baseline migration).
Open questions or spec conflicts: None new in P11.

### 2026-11-20, P10
Built: M2 frontend upload and batch monitoring workspace (`apps/web/src/app/batches/page.tsx`, `apps/web/src/components/forms/BatchUploadPanel.tsx`, `apps/web/src/components/tables/BatchErrorReportPanel.tsx`, `apps/web/src/components/ui/{Badges,Icons,States}.tsx`, `apps/web/src/lib/{labels,format}.ts`, `apps/web/src/lib/api/{types,client,queries}.ts`, updated `apps/web/src/app/dashboard/page.tsx` empty/unfinished states, extended `apps/web/tests/scaffold.test.mjs`, and added Playwright E2E suite `apps/web/tests/e2e/m2.spec.ts`).
Commands run and results: `pnpm --dir apps/web lint`, `pnpm --dir apps/web typecheck`, `pnpm --dir apps/web test` (5/5 passed), and `pnpm --dir apps/web build` (all 11 routes built cleanly) exited `0`. Live Playwright E2E suite (`pnpm --dir apps/web test:e2e` against FastAPI Uvicorn + Celery `--pool=solo` + PostgreSQL 16 + Redis 7.4 + Next.js production server) passed 4/4 (`m1.spec.ts` 2/2 + `m2.spec.ts` 2/2 covering strict template download, invalid CSV 422 error report + CSV download + zero rows persisted + disabled dashboard, valid CSV live Celery scoring to completed dashboard, terminal polling stop verification, queued >60s delay notice, `failed` retry with `409 MODEL_VERSION_MISMATCH`, and manager read-only view); desktop (`1440x900`) and mobile (`390x844`) screenshots inspected with zero horizontal overflow, zero page errors, zero 5xx responses, and zero authenticated console errors. Full repo checks (`python scripts/run.py lint`, `ml-test` 57 passed, `web-test` 5 passed, `api-test` 34 passed against PostgreSQL 16 + Redis 7.4) all exited `0`.
Skills and tools used (and whether each was actually active): `impeccable` (`operate.md` / `craft-floor.md`), `vercel-agent-skills` (`web-design-guidelines`), and Playwright CLI/E2E (`@playwright/test` installed locally; skill docs loaded manually from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: M3 campaign backend (`P11`) and campaign frontend (`P12`), plus `scripts/run.py up/down` hardening (`P13`).
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P10.

### 2026-11-18, P9
Built: Celery worker and batch reconciliation pipeline (`apps/api/app/workers/{celery_app,tasks,reconciliation}.py`, `scripts/reconcile_batches.py`), worker/reconciliation integration tests (`apps/api/tests/test_workers_reconciliation.py`), and recorded observed Windows batch-scoring timing in `README.md`.
Commands run and results: TDD red phase failed 8/8 with `ModuleNotFoundError: No module named 'app.workers.tasks'` / `'app.workers.reconciliation'`. Live Windows end-to-end test (`uvicorn app.main:app` + `celery -A app.workers.celery_app worker --pool=solo` + standalone `celery beat` + Redis 7.4.11 + PostgreSQL 16 on `AMD Ryzen 7 7700 8-Core Processor`, `31.1 GB RAM`, CatBoost `v1` bundle) uploaded the classic 7,043-row CSV via `POST /api/v1/batches`, scored all 7,043 rows in `2.304 s` worker elapsed time (`3.155 s` HTTP submit-to-completed wall time), recovered an unclaimed stale `queued` batch automatically via standalone Celery Beat to `completed`, and ran `scripts/reconcile_batches.py --json` cleanly. After final edits, `python scripts/run.py lint`, `python scripts/run.py ml-test` (57 passed), `python scripts/run.py web-test` (4 passed), and `python scripts/run.py api-test` (34 passed against PostgreSQL 16 + Redis 7) all exited `0`.
Skills and tools used (and whether each was actually active): `test-driven-development`, `systematic-debugging` (used when debugging a blocked `PIPE` buffer deadlock in the live subprocess harness and PostgreSQL `FOR UPDATE` + `outerjoin` locking), and `verification-before-completion` (manual instructions loaded from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: Frontend upload/progress/error/retry UI (`/batches` P10) and `scripts/run.py up/down` process orchestration (P13).
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P9.

### 2026-11-18, P8
Built: M2 upload and batch creation (`apps/api/app/core/csv_utils.py`, `apps/api/app/workers/dispatcher.py`, `apps/api/app/modules/batches/{ingest,schemas,router}.py`), added early `max_rows` enforcement in `ml/src/churnbrief_ml/{schema,validation}.py`, refactored `scripts/load_demo_batch.py` to reuse `dataframe_to_customer_dicts`, refreshed OpenAPI client schema (`openapi.json`, `schema.d.ts`), and added tests in `ml/tests/test_validation.py` and `apps/api/tests/test_batches_upload.py`.
Commands run and results: Verified M1 first (`lint`, `ml-test` 56 passed, `web-test` 4 passed, `api-test` 18 passed against PostgreSQL 16 + Redis 7, offline `next build`, and 2/2 Playwright E2E tests including `/` homepage). TDD red phase for P8 failed with 404/405/422 across all 7 new tests before implementation. After final edits, `python scripts/run.py gen-client`, `python scripts/run.py lint`, `python scripts/run.py ml-test` (57 passed), `python scripts/run.py web-test` (4 passed), and `python scripts/run.py api-test` (26 passed against PostgreSQL 16 + Redis 7, including 7,043-row classic Telco CSV upload returning 202 `queued`, streamed oversize cutoff 413, row-cap 422, 0-customer `validation_failed` persistence, formula-escaped error CSV, live broker-outage `queued` 202 delay notice, failed retry + `MODEL_VERSION_MISMATCH` 409, and analyst/CSRF enforcement) all exited `0`.
Differential review notes (P8): Reviewed upload, filename/CSV escaping, DB transaction boundaries, and retry paths. Verified: (1) filename sanitized across POSIX/Windows separators with dotfiles/control chars rejected and `.csv` enforced before reading; (2) streaming 64 KB chunks halt immediately past `MAX_UPLOAD_MB` and `parse_csv_bytes(..., max_rows=...)` stops past `MAX_UPLOAD_ROWS` before allocating unbounded DataFrames; (3) `escape_csv_cell` escapes `=`, `+`, `-`, `@`, `\t`, `\r` (and leading-space-padded formula triggers) on error CSV downloads; (4) `UploadBatch(status="queued")` and all `Customer` rows + `audit_log` commit atomically before best-effort Redis/Celery dispatch, leaving `queued` intact if Redis fails; (5) `POST /batches`, `GET /batches/{id}/errors`, and `POST /batches/{id}/retry` enforce `require_role(UserRole.ANALYST)` and `get_current_session` CSRF/Origin checks.
Skills and tools used (and whether each was actually active): `test-driven-development` and `differential-review` (manual instructions loaded from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: Worker task `app.workers.tasks.score_batch` implementation and 60s `reconcile_batches` beat task are deferred to P9 per `build-prompt.md` (`workers/dispatcher.py` dispatches by canonical task name `"app.workers.tasks.score_batch"`).
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P8.

### 2026-11-18, Windows CI follow-up

Built: Kept PostgreSQL and Redis startup, readiness, and the test suite in a single Windows Actions step. The step sets connection URLs for its test subprocesses and shuts down the temporary services afterward.
Commands run and results: The original hosted test log showed Redis connection refusal after the setup step. Ran the revised PowerShell step locally with isolated PostgreSQL 16.16 and Redis 7.4.11 instances. All 56 ML, 18 API, and 4 web tests passed and PostgreSQL shut down cleanly.
Skills and tools used: PowerShell, Git, and the installed native service binaries.
Skipped or deferred: The local verification reused installed binaries. The hosted run exercises the archive downloads.
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None.

### 2026-11-18, Public homepage

Built: Added a public homepage at `/` with a labeled demo risk breakdown, a feature overview, and entry points to sign-in and the protected dashboard. Added a homepage link to the sign-in page.
Commands run and results: Frontend lint, type checking, four web tests, and the production build passed. Both Playwright tests passed against the local production build. Verified the homepage at widths of 320, 390, 768, and 1440 pixels and inspected desktop and mobile screenshots.
Skills and tools used: Existing ChurnBrief design tokens, pnpm, and Playwright.
Skipped or deferred: None for the homepage.
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None.

### 2026-11-18, M1 review

Built: Polished the M1 workspace, sign-in, KPI strip, customer filters and tables, and chart presentation. Fixed the high-risk query, malformed CSRF input handling, staged-model readiness verification, and browser session recovery. Added native Windows PostgreSQL and Redis provisioning to CI.
Commands run and results: `python scripts/run.py lint` and `python scripts/run.py test` passed with 56 ML, 18 API, and 4 web tests. `pnpm --dir apps/web build` and the live production Playwright flow passed. Verified model v1, PostgreSQL, and Redis on `/ready`. Playwright covered sign-in, query return, dashboard, filters, SHAP, model info, mobile overflow, and logout retry. Verified the CI startup commands using isolated local Windows PostgreSQL 16.16 and Redis 7.4.11 processes. The hosted Actions job is pending execution.
Skills and tools used: Impeccable context and detector, Web Interface Guidelines and Differential Review instructions, local Playwright, and the Windows toolchain. Review notes and screenshots are in `.agent-tooling/m1-review/`.
Skipped or deferred: M2 uploads and background scoring and M3 campaigns remain scheduled for their build prompts. A live model rollout was not conducted against the demo database.
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None introduced during this review.

### 2026-11-18, P7
Built: M1 frontend design spec (`docs/DESIGN-UI.md`) and Next.js App Router UI (`apps/web/src/`): single-source honesty/exposure labels (`lib/labels.ts`), tabular formatters (`lib/format.ts`), cookie/CSRF typed API client and TanStack Query hooks (`lib/api/{types,client,queries}.ts`), offline-safe `layout.tsx` & `globals.css` (removed `next/font/google`), `Providers`, role-aware `AppShell` with readiness banner & mobile menu, `ui/{Badges,States,Icons}`, Recharts charts (`ProbabilityHistogramChart`, `ContractExposureChart`, `ShapBarChart`, `CalibrationCurveChart`, `GlobalShapChart`), M1 routes (`page.tsx`, `login`, `dashboard`, `customers`, `customers/[id]`, `model`), M2/M3 placeholder views (`batches`, `campaigns`), static honesty tests (`tests/scaffold.test.mjs`), and Playwright E2E suite (`playwright.config.ts`, `tests/e2e/m1.spec.ts`).
Commands run and results: Added Frontend tooling commits to `.agent-tooling/setup-report.md` and installed `recharts`, `@tanstack/react-query`, `openapi-typescript` (also needed for P4 `gen-client`), and `@playwright/test` (+ Chromium). Verified `pnpm --dir apps/web lint`, `pnpm --dir apps/web typecheck`, `pnpm --dir apps/web test` (4/4 passing), `pnpm --dir apps/web build` (Turbopack offline production build across all 11 routes, clearing `.next` outside sandbox on Windows so Turbopack's loader IPC connects), live Playwright E2E `pnpm --dir apps/web test:e2e` against FastAPI (`127.0.0.1:8000`) + `next start` (`localhost:3000`) (verified unauth redirect -> bad login error -> dashboard 7,043/26.6%/1,506/\$1,679,808 KPIs -> `/customers` filters -> `/customers/[id]` 22-feature raw log-odds SHAP + appearances -> `/model` 0.8464 ROC-AUC + calibration + snapshot limitations -> mobile `390x844` zero horizontal overflow -> logout revocation -> zero authenticated console/page/5xx errors; inspected desktop & mobile screenshots), and final `python scripts/run.py lint` and `python scripts/run.py test` after all edits.
Skills and tools used (and whether each was actually active): `web-design-guidelines`, `react-best-practices` (`vercel-labs/agent-skills`), and `impeccable` (manual instructions loaded from `.agent-tooling/sources/`); `playwright-mcp` inactive (MCP not configured, verified with local `@playwright/test` instead).
Skipped or deferred: CSV upload controls (`/batches` M2) and campaign builder/approval actions (`/campaigns` M3) are intentionally deferred to P10 and P12 per build plan.
Latest migration: `0001_baseline`.
Open questions or spec conflicts: Note that on Windows inside this restricted sandbox, `next build` (Turbopack CSS loader IPC) requires running outside the sandbox after clearing any incomplete `.next`; `next dev`, `lint`, `typecheck`, and `test` run normally inside the sandbox.

### 2026-11-18, P5 & P6
Built: P5 auth/CSRF/roles (`apps/api/app/core/{csrf,deps}.py`, `apps/api/app/modules/auth/{schemas,service,router}.py`, `UserRole` enum fix in `auth/models.py`) and P6 read-only API + demo loader (`apps/api/app/modules/{scoring,batches,customers,explain}/{schemas,service,router}.py`, registered all 5 routers in `modules/__init__.py`, `scripts/load_demo_batch.py`, `settings` support in `scripts/promote_model.py`, `load-demo` and `bootstrap` in `scripts/run.py`, refreshed `openapi.json` and `schema.d.ts` via `gen-client`). Added tests in `apps/api/tests/test_auth.py` and `apps/api/tests/test_readonly_api.py`.
Commands run and results: TDD red phase failed collection with `ModuleNotFoundError: No module named 'app.core.deps'`. `python scripts/run.py bootstrap` + `python scripts/run.py load-demo` loaded and scored all 7,043 classic Telco rows (`status=completed`, `rows=7043`). Live Uvicorn + `curl.exe` verified `POST /auth/login` -> `204` (`churnbrief_session` HttpOnly + `churnbrief_csrf`), `GET /auth/me` -> `200`, `GET /batches` -> `total=1`, `GET /batches/{id}` -> `row_count=7043`, `GET /batches/{id}/summary` -> `total_customers=7043 avg_prob=0.2658 high=1506 med=1532 low=4005 rar=1679807.67`, `GET /customers` -> `total=7043`, `GET /customers/{id}` -> profile + appearances, `GET /customers/{id}/explanation` -> 22 CatBoost factors, `GET /models/current` -> `v1` + 22 global SHAP entries, `POST /auth/logout` (with `X-CSRF-Token` + `Origin`) -> `204`, and `GET /auth/me` post-logout -> `401`. `python scripts/run.py gen-client`, `python scripts/run.py lint`, and `python scripts/run.py test` (56 ML, 17 API against PostgreSQL 16 + Redis 7, 1 Web) all exited `0`.
Differential review notes (P5): Reviewed `auth/*`, `core/{csrf,deps,security}.py`, and read-only query services. Verified: (1) opaque 256-bit tokens hashed with SHA-256 before DB persistence, never logged or returned in JSON; (2) `churnbrief_session` is `HttpOnly` and `SameSite=lax`; (3) CSRF double-submit + DB `csrf_hash` (`secrets.compare_digest`) + `Origin`/`Referer` check enforced inside `get_current_session` for all authenticated `POST`/`PUT`/`PATCH`/`DELETE` routes rather than per-route opt-in; (4) Redis login rate limiter hashes `(email, request.client.host)` and pairs with dummy Argon2 verification on unknown emails; (5) all `customers`/`batches` queries are parameterized (`ILIKE` wildcards escaped) and scoped by explicit `batch_id`.
Skills and tools used (and whether each was actually active): `test-driven-development`, `verification-before-completion`, and `differential-review` (manual instructions loaded from `.agent-tooling/sources/`); Context7 not active in this session.
Skipped or deferred: None for P5 or P6.
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P5/P6.

### 2026-11-18, P4
Built: P4 API core infrastructure (`apps/api/app/core/{config,db,errors,logging,security,audit,models}.py`), SQLAlchemy 2.0 ORM models (`auth/models.py`, `batches/models.py`, `customers/models.py`, `campaigns/models.py`), Alembic configuration and baseline migration `0001_baseline_schema.py` covering all 11 canonical tables and CHECK/UNIQUE/partial-index constraints, `/health` and `/ready` + module-level `app = create_app()` in `apps/api/app/main.py`, `scripts/promote_model.py`, `scripts/seed_users.py`, `scripts/seed_actions.py`, `openapi-typescript` devDependency in `apps/web/package.json`, and `migrate`, `promote`, `seed`, `gen-client` in `scripts/run.py`. Added integration tests in `apps/api/tests/test_foundation.py`.
Commands run and results: `python scripts/run.py gen-client` exported `apps/web/src/lib/api/openapi.json` and generated `schema.d.ts` via `openapi-typescript 7.13.0`. `python scripts/run.py migrate` applied `0001_baseline` cleanly to PostgreSQL 16. `python scripts/run.py promote` validated `models/versions/v1/`, ran fixture inference, updated `models/CURRENT` to `v1`, and inserted `model_versions` (`is_current=True`). `python scripts/run.py seed` seeded 2 demo users and 4 assumed placeholder actions. Uvicorn (`app.main:app`) returned `/health` HTTP 200 and `/ready` HTTP 200 (`database.ok=true`, `model.ok=true`, `model_family=catboost`, `redis.ok=false` reported separately). `python scripts/run.py lint` exited `0`; `python scripts/run.py api-test` (against PostgreSQL 16) passed 10 tests (including `alembic upgrade head` -> `downgrade base` -> `upgrade head` on empty isolated schema, constraint rejections, `/ready` failure modes, and seed password guard); `python scripts/run.py test` exited `0` (56 ML, 10 API, 1 Web).
Skills and tools used (and whether each was actually active): `writing-plans` (manual instructions loaded); Context7 not active in this session (inspected installed `sqlalchemy 2.1.9`, `alembic 1.20.1`, `pydantic-settings 2.16.3`, `fastapi 0.163.2` directly).
Skipped or deferred: None for P4. (Added `openapi-typescript` to `apps/web` as specified in `AGENTS.md` stack lock for `gen-client`.)
Latest migration: `0001_baseline`.
Open questions or spec conflicts: None new in P4.

### 2026-11-18, P3
Built: P3 model runtime in `apps/api/app/ml_runtime/` (`__init__.py`, `loader.py`, `predictor.py`, `shap_service.py`) and comprehensive tests in `apps/api/tests/test_ml_runtime.py`. Only `ml_runtime` imports CatBoost/joblib in `apps/api/`.
Commands run and results: TDD red phase failed collection with `ModuleNotFoundError: No module named 'app.ml_runtime.loader'`. After implementation and final edits, `python scripts/run.py lint` exited `0`; `python scripts/run.py api-test` passed 6 tests (tampered artifact rejection, missing/empty/mismatched `CURRENT` pointer rejection, runtime vs training prediction parity, `[0, 1]` probability bounds, `Decimal` input parity, and raw-score additivity `base_value + sum(shap) == raw_score` for both CatBoost and Logistic Regression); `python scripts/run.py test` exited `0` (56 ML, 6 API, 1 Web).
Skills and tools used (and whether each was actually active): `test-driven-development` (manual instructions loaded from `.agent-tooling/sources/superpowers/skills/`); Context7 not active in this session (inspected installed `catboost 1.2.10` `ShapValues` and `RawFormulaVal` behavior directly).
Skipped or deferred: None for P3.
Latest migration: none.
Open questions or spec conflicts: None new in P3.

### 2026-11-18, P2
Built: P2 training, evaluation, calibration, explanation, and bundle modules in `ml/src/churnbrief_ml/` (`evaluate.py`, `calibrate.py`, `explain.py`, `bundle.py`, `train.py`) and wired `train` in `scripts/run.py` (with `.env` loading). Added unit and end-to-end training tests in `ml/tests/test_evaluate.py`, `ml/tests/test_calibrate_explain.py`, and `ml/tests/test_bundle_train.py`. Generated immutable bundle `models/versions/v1/` (CatBoost selected over Logistic Regression on 5×3 repeated CV PR-AUC `0.6719` vs `0.6612`, `sigmoid` calibration selected via inner CV, `test_evaluated` guard written) and `docs/model-report.md`.
Commands run and results: TDD red phase failed collection with `ModuleNotFoundError` for `churnbrief_ml.{bundle,calibrate,evaluate}` as expected. `python scripts/run.py train` (with local MLflow server at `127.0.0.1:5000`) exited `0`, logged 4 `FINISHED` MLflow runs (`v1-dummy-cv`, `v1-logistic_regression-cv`, `v1-catboost-cv`, `v1-final-catboost`), and wrote `models/versions/v1/` (`roc_auc=0.84641`, `pr_auc=0.66460`, `brier_score=0.13489`, `log_loss=0.41398`, `ece=0.01685`, `top_decile_lift=2.859`, `recall_at_top_10_pct=0.2861`, `recall_at_top_20_pct=0.5134` on untouched 1,409-row test split). Verified `verify_bundle_manifest` passed; verified second `python scripts/run.py train` refused with `TestAlreadyEvaluatedError` (exit `1`). `python scripts/run.py lint` exited `0`; `python scripts/run.py test` passed (56 ML, 1 API, 1 Web).
Skills and tools used (and whether each was actually active): `test-driven-development` and `verification-before-completion` (manual instructions loaded from `.agent-tooling/sources/superpowers/skills/`); Context7 not active in this session (inspected installed `catboost 1.2.10` and `scikit-learn 1.9.1` signatures directly).
Skipped or deferred: None for P2. (Temporary MLflow server stopped after verifying logged runs.)
Latest migration: none.
Open questions or spec conflicts: None new in P2.

### 2026-11-18, P1
Built: P1 data foundation in `ml/src/churnbrief_ml/`: `schema.py` (20 required + 1 optional `Churn` contract, `COLUMN_TO_DB`, `ALLOWED_VALUES`, `parse_csv_bytes`/`read_csv_strings` preserving all fields as strings with UTF-8 BOM handling), `validation.py` (`validate_dataframe`, `validate_csv_bytes`, `validate_csv_file` rejecting missing/unknown/duplicate columns, empty/zero-row CSVs, duplicate/invalid `customerID`, implicit numeric notation like `007`/`1e3`, out-of-range numbers, disallowed categories, and blank `TotalCharges` when `tenure > 0`, capped at 100 reported errors), `cleaning.py` (`clean_dataframe` trimming whitespace, setting blank `TotalCharges` with `tenure=0` to `0.0`, mapping `Churn` Yes/No to 1/0), `features.py` (3 engineered features `n_addon_services`, `is_autopay`, `charges_per_tenure_month` and 22-feature ordered allow-list excluding `customerID` and `Churn`), `split.py` (stratified 80/20 split seed 42, JSON save/load with SHA-256 `split_hash`), and `ml/notebooks/01_eda.ipynb` (EDA on development split only). Added unit tests in `ml/tests/test_validation.py`, `ml/tests/test_cleaning_features.py`, and `ml/tests/test_split.py`.
Commands run and results: TDD red phase failed collection with `ModuleNotFoundError` for `churnbrief_ml.{cleaning,split,schema}` as expected. After implementation, `python scripts/run.py lint` exited 0; `python scripts/run.py ml-test` passed 46 tests (including classic CSV 7,043-row validation and 11 blank `TotalCharges` rows); `python scripts/run.py test` exited 0 (46 ML, 1 API, 1 Web); `python -m churnbrief_ml.split` run twice produced identical `split_hash=902c3aa0af603e7619a204c57beada3622ee05c79bb36c62bc5c33c72c76567f` (5,634 train / 1,409 test); executed all code cells of `ml/notebooks/01_eda.ipynb` against the 5,634-row dev split (26.5353% churn rate, 8 blank `TotalCharges` in dev split, 0 nulls after cleaning).
Skills and tools used (and whether each was actually active): `test-driven-development` (manual instructions loaded from `.agent-tooling/sources/superpowers/skills/test-driven-development/SKILL.md`); `systematic-debugging` not needed.
Skipped or deferred: None for P1. (`ml/data/processed/` added to `.gitignore` so generated split JSON is not committed).
Latest migration: none.
Open questions or spec conflicts: None new in P1.

### 2026-11-18, P0 verification

Built: Finalized the P0 scaffold. CI runs lint and smoke tests on Windows. The frontend typecheck runs Next.js type generation to support a clean checkout.
Commands run and results: Clean Windows clone passed locked `uv sync` for ML and API, `pnpm install --frozen-lockfile`, `python scripts/run.py lint`, and `python scripts/run.py test` (one test in each project). The local checks used Node 22.22.2 and Python 3.12.10. The `churnbrief` role connected to the `churnbrief` database on PostgreSQL 16.16 using the local settings. Redis 7.4.11 answered `PONG`, and MLflow `/health` returned `OK`.
Skills and tools used: Git, PowerShell, uv, pnpm, PostgreSQL client, and the local Redis and MLflow processes. No optional agent integrations were activated during final verification.
Skipped or deferred: P1 implementation and its dataset checks. The classic Telco CSV is absent and must be supplied manually for P1 acceptance.
Latest migration: none.
Open questions or spec conflicts: See the original P0 handoff for remaining design questions. The PostgreSQL login issue and CI service setup noted there have been resolved.

### 2026-11-18, P0 scaffold
Built: monorepo scaffold. `ml/` (`churnbrief-ml`, Python 3.12 uv project, hatchling, `src/churnbrief_ml`), `apps/api/` (`churnbrief-api`, Python 3.12 uv project, editable path dependency on `../../ml`, `app/` package tree with `create_app()`, empty `ALL_ROUTERS`, domain module packages, `ml_runtime`, `workers`, `alembic/versions`), `apps/web/` (create-next-app 16.4.6: TypeScript strict, Tailwind v4, App Router, ESLint, `src/`, pnpm; route/component/lib folders; generated `apps/web/AGENTS.md` removed so it cannot shadow this file). `scripts/run.py` (standard library only: `lint`, `test`, `ml-test`, `api-test`, `web-test`; later tasks print "not implemented yet" and exit 1; finds uv/pnpm on Windows and falls back to a temp `UV_CACHE_DIR` when the default cache is not writable). `.gitignore`, `.env.example` (all system-arch section 5 variables plus session, attempts, and demo passwords), local `.env` (git-ignored), `.github/workflows/ci.yml` (ubuntu runner with Postgres 16 and Redis 7 services; uv, pnpm, lint, test). Scaffold smoke tests in all three projects. Agent tooling: Core sources cloned and `.agent-tooling/setup-report.md` written.
Commands run and results: `python scripts/run.py lint` exit 0 (ruff on ml, api, and scripts; eslint; `tsc --noEmit`). `python scripts/run.py test` exit 0 (ml 1 passed, api 1 passed, web 1 passed). `python scripts/run.py migrate` prints "not implemented yet" and exits 1. `uv sync --frozen --offline` exit 0 for ml (101 packages) and api (124 packages). `pg_isready -h 127.0.0.1` reports "accepting connections" (PostgreSQL 16 at `C:\Program Files\PostgreSQL\16`). `psql -U churnbrief -d churnbrief -c 'SELECT 1'` fails with "password authentication failed": the role or database is not created yet. Redis 7.4.11 msys2 ZIP SHA-256 `EC6299...2A2A9` matches the release's published hash; started on 127.0.0.1:6379; `redis-cli ping` returns `PONG`. MLflow server (sqlite under `mlruns/`) `/health` returns `OK`, then the server was stopped. `pnpm build`: passes after clearing `apps/web/.next` with network access. In the offline sandbox it fails because the create-next-app template layout fetches Geist from Google Fonts; P7 should switch to `next/font/local` or system fonts per DESIGN-UI. One earlier run hit a transient Turbopack PostCSS child-process panic from a stale `.next`.
Skills and tools used (and whether each was actually active): writing-plans and verification-before-completion (manual instructions loaded from `.agent-tooling/sources/superpowers`). Context7 was not active (no MCP configured); used installed package metadata and create-next-app `--help` instead.
Skipped or deferred: Frontend agent tooling group (deferred to before P7). `churnbrief` DB role and database creation (needs the user's `postgres` password; run the README `createuser`/`createdb` commands with the password from `.env`). Redis runs as a foreground process started by the agent, not a service; restart it after a reboot with the README command (binary at `C:\Users\ashra\.local\redis-7.4.11\Redis-7.4.11-Windows-x64-msys2\`).
Latest migration: none
Open questions or spec conflicts: (1) system-arch section 3 shows `models/current` ("pointer or atomic directory reference") while DESIGN 3.5, section 13, and AGENTS use the plain-text file `models/CURRENT`; scaffold follows `models/CURRENT`. (2) system-arch section 3 lists `core/csrf.py` while AGENTS lists `core/audit.py`; both will be added in P4/P5. (3) CI runs on Linux GitHub runners while local development is native Windows; the task runner is cross-platform. (4) uv resolved current majors (pandas 3.1, SQLAlchemy 2.1, numpy 2.5); compatibility will be confirmed when P1+ code lands.

### 2026-11-18, Native Windows setup

- Updated the setup, architecture, and acceptance checks to run directly from Windows PowerShell. Python 3.12 matches the existing portfolio backend virtual environment. The local Redis plan uses a Windows build of Redis 7.4. Celery uses one solo worker and one standalone beat process.
- Checked accessible folders on `C:\`, `F:\`, and `G:\` and the Windows service list. PostgreSQL 16, Redis 7, and `uv` were not found. The existing portfolio backend virtual environment ran Python 3.12.10. Node and pnpm were present.
- Used PowerShell, `rg`, and upstream documentation. Verified all eight Markdown files with the existing virtual environment, parsed the PowerShell examples, and checked for obsolete runtime instructions. Service and application checks remain for P0 and later. Native Windows Celery requires the P9 acceptance run. Latest migration: none.

### 2026-11-18, Project rename

- Adopted ChurnBrief across the documentation. The planned repository slug and local database use `churnbrief`, the ML package imports as `churnbrief_ml`, and the session cookies use the `churnbrief_` prefix.
- Searched all eight Markdown files with `rg` and verified the project name and planned identifiers are consistent. No build prompt ran. Latest migration: none.

### 2026-11-18, planning
Built: nothing yet. Specs, errata and build prompts are written.
Latest migration: none.
