# ChurnBrief: DESIGN.md

Design and analysis for ChurnBrief v1 / v1.5 / v2 (revised 2026-11-18). Companion docs: `system-arch.md`, `APPLICATION_FLOW.md`.

## 1. Scope by release

| Release | Contents |
|---|---|
| **v1 (MVP)** | Data pipeline, LR baseline + CatBoost + calibration, auth (2 roles), CSV upload + validation, batch scoring, risk dashboard, customer explorer + profile with SHAP, basic campaign planner (budget, actions, eligibility, greedy selection, approval, CSV export), model info page |
| **v1.5** | What-if simulator (model sensitivity), K-Means segmentation, CSV/PDF reports |
| **v2 (optional)** | ILP optimizer, simulated drift monitoring, synthetic uplift harness |

Rule: nothing from a later release starts before the earlier release works end to end. V1 implementation milestones: M1 ML + authentication + read-only product; M2 upload + reliable batch processing; M3 campaign decisions + approval. Do not begin V1.5 until all V1 acceptance checks pass.

**Evidence labels:** `Observed` = benchmark fields/labels, `Predicted` = fitted model output, `Assumed` = editable business inputs, `Calculated` = deterministic combination of predictions and assumptions, `Simulated` = synthetic test data. Do not call simulated drift monitoring real production drift.

---

## 2. Data design

### 2.1 Source
Classic IBM Telco Customer Churn CSV (7,043 rows, 21 columns, about 26.5% churn).
If the enhanced IBM version is used instead, drop `Churn Reason`, `Churn Score`, `CLTV`, `Churn Label`, `Churn Value` before any modeling.

### 2.2 Input schema (also the upload template)

| Column | Type | Allowed values / notes |
|---|---|---|
| customerID | string | unique within a file, 1-64 chars, becomes `external_id` |
| gender | cat | Male, Female |
| SeniorCitizen | int | 0 or 1 (treated as categorical) |
| Partner | cat | Yes, No |
| Dependents | cat | Yes, No |
| tenure | int | 0-120 months |
| PhoneService | cat | Yes, No |
| MultipleLines | cat | Yes, No, No phone service |
| InternetService | cat | DSL, Fiber optic, No |
| OnlineSecurity, OnlineBackup, DeviceProtection, TechSupport, StreamingTV, StreamingMovies | cat | Yes, No, No internet service |
| Contract | cat | Month-to-month, One year, Two year |
| PaperlessBilling | cat | Yes, No |
| PaymentMethod | cat | Electronic check, Mailed check, Bank transfer (automatic), Credit card (automatic) |
| MonthlyCharges | float | 0-500 |
| TotalCharges | float | may be blank only when tenure = 0 |
| Churn | cat, optional | Yes/No. Ignored for scoring, used only for evaluation views |

Uploads with unknown columns, missing required columns or values outside the allowed sets are rejected (strict validation, see section 6).

### 2.3 Cleaning rules
- Trim whitespace. `TotalCharges` blank with `tenure = 0` becomes `0.0`. Blank with `tenure > 0` is a validation error.
- `Churn` Yes/No becomes 1/0 (training only).
- Duplicate `customerID` inside one file is a validation error.

### 2.4 Feature engineering (one shared function used by training and serving)
- `n_addon_services`: count of Yes across OnlineSecurity, OnlineBackup, DeviceProtection, TechSupport, StreamingTV, StreamingMovies
- `is_autopay`: PaymentMethod contains "automatic"
- `charges_per_tenure_month`: TotalCharges / max(tenure, 1)

Keep it this small. Additional features need a documented reason and a CV gain.

### 2.5 Leakage and split rules
- `customerID` is never a model feature.
- No target-derived column is allowed in the feature set. `feature_schema.json` is the allow-list, and a test asserts that serving features equal training features.
- No timestamps exist, so there is **no temporal split**. Use a stratified 80/20 train/test split with a fixed seed. The test set is touched once, at the end.
- Tuning and calibration use only the 80% train portion (5-fold stratified CV).

---

## 3. ML pipeline spec

### 3.1 Models
| Model | Purpose |
|---|---|
| DummyClassifier (prior) | Floor for every metric |
| Logistic Regression (one-hot + scaling, L2) | Interpretable baseline |
| CatBoost (native categorical handling) | Main model; small random or Optuna search, about 30-50 trials |

### 3.2 Calibration procedure
1. Tune CatBoost params by 5-fold CV on the train set.
2. Collect out-of-fold (OOF) raw predictions with the tuned params.
3. **Select the calibration method without evaluating it on the same labels used to fit it.** Use an additional nested/held-out evaluation inside the 80% development portion: fit sigmoid and isotonic on calibration folds and compare on disjoint validation folds. For a small dataset, sigmoid is the default when the comparison is inconclusive. Record exact folds, seeds and selection rule.
4. After method selection, produce OOF raw scores for the entire development set and fit the chosen single calibrator on those OOF scores. Fit the final CatBoost on the full development set. Preserve the raw-score convention (CatBoost raw formula value / logit, not probability), using the same convention at fit and inference time.
5. Touch the 20% test set once: compute raw scores, apply the frozen calibrator, and report calibrated and uncalibrated results. Never tune based on this test score.

The calibrator is a separate artifact from the model. SHAP explains the raw model (see 3.4).

### 3.3 Metrics (all reported on test, plus CV mean and std)
ROC-AUC, PR-AUC, Brier score, log-loss, calibration curve and ECE, top-decile lift, recall at top 10% / 20%, and a cost-based threshold analysis with editable FP/FN costs.

Model selection rule: prefer the simpler logistic baseline unless CatBoost demonstrates a convincing repeated-CV improvement in PR-AUC without unacceptable calibration degradation (Brier/log-loss). Record fold-wise scores, uncertainty, inference time and selection rationale. Do not treat a one-standard-deviation margin as a formal significance test. Indicative ROC-AUC ranges are not acceptance criteria.

### 3.4 Explainability
- Use CatBoost's native SHAP (`get_feature_importance(type="ShapValues")`), which handles categorical features correctly.
- Values are **contributions to the raw model score (log-odds)**, not to the calibrated probability. The UI wording is "factors pushing this customer's risk up or down", never "percentage points".
- Per prediction, store the top 5 factors by absolute value at batch time. Compute the full vector on demand for the profile page.
- Global importance is computed at training time and saved as `global_shap.json`.

### 3.4b Segmentation (v1.5)
K-Means on scaled numeric features plus one-hot of the main service/contract fields. Choose k in 3-6 by silhouette plus interpretability. Each segment gets a profile (size, avg tenure, avg charges, avg churn probability, top traits).

### 3.5 Training artifacts (immutable `models/versions/<version>/`, pointer `models/CURRENT`, and MLflow)
`model.cbm` (or `model.joblib` for a chosen LR model), `calibrator.joblib`, `feature_schema.json`, `metrics.json`, `global_shap.json`, `reference_stats.json` (feature distributions, used only for labeled simulated drift in v2), `manifest.json` (immutable version, model family, ordered feature schema and hash, SHA-256 for every artifact, data SHA-256, git SHA, seed, MLflow run id, trained_at, calibration input type). API and worker verify manifest and artifact hashes on startup. The SHAP adapter must support the chosen model family; CatBoost SHAP values are in raw-score/log-odds space.

The plain-text `models/CURRENT` pointer holds the promoted version; `EXPECTED_MODEL_VERSION` matches it. Never use a symlink. Never commit actual model artifacts or raw datasets. On a clean clone, start the local dependencies documented in the README, then run `python scripts/run.py bootstrap` before `python scripts/run.py up`. Bootstrap requires the user to place the licensed classic CSV at `ml/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv`. It trains or stages a permitted artifact, migrates the database, and seeds demo users. The user supplies the dataset manually. If a permissible prebuilt artifact is bundled in a release, document its provenance and checksum.

---

## 4. Database schema (PostgreSQL, Alembic migrations)

```sql
CREATE TYPE user_role AS ENUM ('analyst','manager');

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL,            -- stored lowercase
  password_hash TEXT NOT NULL,
  full_name TEXT,
  role user_role NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  csrf_hash TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ
);
CREATE INDEX ON sessions (user_id);

CREATE TABLE model_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  mlflow_run_id TEXT,
  artifact_path TEXT NOT NULL,
  metrics JSONB NOT NULL,
  feature_schema JSONB NOT NULL,
  data_sha256 TEXT NOT NULL,
  trained_at TIMESTAMPTZ NOT NULL,
  is_current BOOLEAN NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_current_model ON model_versions (is_current) WHERE is_current;

CREATE TABLE upload_batches (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  filename TEXT NOT NULL,
  file_sha256 TEXT NOT NULL,
  uploaded_by UUID NOT NULL REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('validation_failed','queued','scoring','completed','failed')),
  row_count INT,
  error_count INT NOT NULL DEFAULT 0,
  error_report JSONB,                    -- first 100 errors
  model_version_id UUID REFERENCES model_versions(id),
  celery_task_id TEXT,                -- informational only, not a claim lock
  scoring_attempt INT NOT NULL DEFAULT 0,
  started_at TIMESTAMPTZ,
  lease_expires_at TIMESTAMPTZ,
  error_code TEXT,
  error_message TEXT,                  -- sanitized, never traceback/PII
  CONSTRAINT valid_batch_payload CHECK (
    status = 'validation_failed' OR (model_version_id IS NOT NULL AND row_count > 0)
  ),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at TIMESTAMPTZ
);

CREATE TABLE customers (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  batch_id UUID NOT NULL REFERENCES upload_batches(id) ON DELETE CASCADE,
  external_id TEXT NOT NULL,
  gender TEXT, senior_citizen SMALLINT, partner TEXT, dependents TEXT,
  tenure INT, phone_service TEXT, multiple_lines TEXT, internet_service TEXT,
  online_security TEXT, online_backup TEXT, device_protection TEXT, tech_support TEXT,
  streaming_tv TEXT, streaming_movies TEXT, contract TEXT, paperless_billing TEXT,
  payment_method TEXT, monthly_charges NUMERIC(8,2), total_charges NUMERIC(10,2),
  churn_label BOOLEAN,                   -- optional, evaluation only
  UNIQUE (batch_id, external_id)
);
CREATE INDEX ON customers (batch_id);
CREATE INDEX ON customers (external_id);

CREATE TABLE predictions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
  model_version_id UUID NOT NULL REFERENCES model_versions(id),
  churn_probability NUMERIC(6,5) NOT NULL,
  raw_score DOUBLE PRECISION NOT NULL,
  top_factors JSONB NOT NULL,            -- [{feature, value, shap}] top 5
  scored_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (customer_id, model_version_id)
);
CREATE INDEX ON predictions (churn_probability DESC);

CREATE TABLE action_catalog (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  description TEXT,
  default_cost NUMERIC(10,2) NOT NULL,
  default_save_rate NUMERIC(4,3) NOT NULL,   -- placeholder assumption
  is_active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE campaigns (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  batch_id UUID NOT NULL REFERENCES upload_batches(id),
  created_by UUID NOT NULL REFERENCES users(id),
  approved_by UUID REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'draft',  -- draft|previewed|approved|archived
  budget NUMERIC(12,2) NOT NULL,
  margin NUMERIC(4,3) NOT NULL,
  horizon_months INT NOT NULL,
  min_probability NUMERIC(4,3) NOT NULL DEFAULT 0,
  assumptions_note TEXT,
  preview_totals JSONB,
  revision INT NOT NULL DEFAULT 1 CHECK (revision > 0),
  preview_revision INT,
  preview_input_hash TEXT,
  selection_run_id UUID,
  approved_input_hash TEXT,
  archived_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  approved_at TIMESTAMPTZ
);

CREATE TABLE campaign_actions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  catalog_action_id UUID REFERENCES action_catalog(id),
  name TEXT NOT NULL,
  cost_per_customer NUMERIC(10,2) NOT NULL,
  assumed_save_rate NUMERIC(4,3) NOT NULL,
  eligibility JSONB NOT NULL DEFAULT '[]',
  max_customers INT
);

CREATE TABLE campaign_assignments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  selection_run_id UUID NOT NULL,
  customer_id UUID NOT NULL REFERENCES customers(id),
  campaign_action_id UUID NOT NULL REFERENCES campaign_actions(id),
  probability NUMERIC(6,5) NOT NULL,
  customer_value NUMERIC(12,2) NOT NULL,
  expected_gain NUMERIC(12,2) NOT NULL,
  cost NUMERIC(10,2) NOT NULL,
  rank INT NOT NULL,
  UNIQUE (campaign_id, customer_id)       -- one action per customer
);

CREATE TABLE audit_log (
  id BIGSERIAL PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  payload JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Notes:
- The SQL above is the **canonical V1 schema**; use it directly in the baseline Alembic migration. `validating` is an in-request phase, not a persisted state. Invalid uploads persist only a `validation_failed` batch row with error report and no customers; the HTTP 422 includes `batch_id`.
- For scoring progress, compute the count of distinct matching predictions joined to customers for the batch and its pinned model version; there is **no `scored_rows` column**.
- Add `CHECK` constraints: probabilities/save rates in [0,1], budget/cost nonnegative, margin in [0,1], horizon positive, scored rows >= 0; use SQL enum/check for batch/campaign states. Create supporting indexes on `predictions(model_version_id, churn_probability DESC)` and `customers(batch_id, external_id)`.
- `campaign_assignments` is the frozen snapshot produced by the last preview; changes to draft inputs **invalidate and delete** the snapshot inside one DB transaction. Approval must use the exact frozen snapshot and write a single immutable audit entry.
- Use a transactional outbox or a DB-backed reconciliation scanner for the DB-commit-to-Celery-enqueue gap. The V1 minimal choice: commit batch in `queued`, attempt enqueue, and have a periodic/manual reconciliation command enqueue any queued batch without a live task (duplicate tasks remain safe).
- Risk tier is **not stored**. It is computed on read from `churn_probability` and the configured thresholds, so changing thresholds never needs a rewrite.
- The cross-batch view is called **'appearances across uploads'**, not behavioral or longitudinal customer history. A shared `external_id` is only an identity match within this demo; uploads have no verified time sequence or outcome progression.
- Editing a `previewed` campaign sets it back to `draft` and deletes its assignments.

---

## 5. Business logic

### 5.1 Risk tiers (defaults, configurable in settings)
High: probability >= 0.50. Medium: 0.25 to < 0.50. Low: < 0.25.

### 5.2 Revenue at risk
`revenue_at_risk = P(churn) x MonthlyCharges x 12` (annualized recurring **revenue exposure**, not profit loss or causal treatment value). The dashboard KPI is the sum over the batch, with the horizon and definition shown on the card.

### 5.3 Campaign math (all inputs editable and stored on the campaign)
```
customer_value = MonthlyCharges x margin x horizon_months
expected_gain  = P(churn) x assumed_save_rate x customer_value - action_cost
```
Defaults: margin 0.30, horizon 12 months. This replaces the earlier "expected remaining months" idea, because remaining lifetime cannot be estimated from this dataset.

Seeded catalog actions (placeholders, labeled as assumptions): 10% discount for 3 months, proactive support call, contract-upgrade offer, free tech-support trial.

### 5.4 Eligibility rules
JSON list of conditions, all must hold (AND):
```json
[{"field": "Contract", "op": "eq", "value": "Month-to-month"},
 {"field": "tenure", "op": "gte", "value": 6}]
```
Ops: `eq, neq, in, gte, lte, between`. Fields come from a whitelist of customer columns plus `probability`. Rules are evaluated in Python against typed values, never by string-building SQL.

### 5.5 Selection algorithm (greedy, v1)

**Per eligible customer-action pair** compute `gain = probability * assumed_save_rate * customer_value - cost`. Only pairs with `gain > 0` are candidates. Enforce at most one action per customer, action `max_customers`, and total `cost <= budget`. With zero-cost actions, order by gain rather than dividing by zero. The greedy algorithm is a deterministic heuristic, **not** a guarantee of maximum total expected gain.

1. Enumerate **all** eligible `(customer_id, action_id)` pairs (do not discard second-best actions up front). Sort by: zero-cost positive-gain actions first (descending gain), then positive-cost pairs by `gain/cost` descending, then gain descending, then `customer_id`, `action_id` ascending. Treat monetary values as `Decimal` cents for budget comparisons.
2. Walk every pair in sorted order. `continue` if customer already assigned; `continue` if action capacity reached; `continue` if candidate cost exceeds **remaining** budget. Never `break` solely because a candidate is too expensive; cheaper pairs may fit later.
3. Insert selected assignments and recompute totals from the selected immutable rows, not from frontend values. `expected_saved_customers = sum(probability * assumed_save_rate)`. A customer's value is `MonthlyCharges * margin * horizon_months` under explicit assumptions; this is a simplified proxy, not measured CLV.
4. Running preview creates a new `selection_run_id`, resets the prior assignments transactionally, saves preview inputs/revision/hash, and sets `status = previewed`. Rerunning with unchanged inputs is deterministic. The preview's calculation is evidence category `Calculated` and its save rates are `Assumed`.

**Stale-preview protection:** Every input edit to a draft/previewed campaign increments `revision`, clears `preview_revision`/`preview_input_hash`/`preview_totals`, deletes preview assignments, and returns the state to `draft`. A preview freezes the canonical serialized inputs (campaign properties, actions, eligibility, action capacities, selected batch and model version) and computes `preview_input_hash`. The approve endpoint uses a DB transaction and row lock, verifies `preview_revision == revision`, matches the frozen hash, confirms batch completion and pinned model version, verifies assignments/totals, and then sets `approved_by`, `approved_at`, and `approved_input_hash`. It is safe under concurrent approval requests; the second returns 409. Approved campaigns and assignments cannot be edited. Exports use the frozen approved assignments and snapshot assumptions, not live action catalog defaults.

**Validation:** Finite, nonnegative monetary amounts; `0 <= save_rate, probability, margin <= 1`; positive horizon; eligibility on allow-listed typed fields; batch must be completed with a pinned model version. Be clear that a `10% discount for three months` action's `cost` needs to be entered as an estimated full per-customer campaign cost (including any discount), not implicitly recomputed from its name.

**Tests:** total cost <= budget, <=1 action per customer, action capacities, eligibility, no nonpositive gains, deterministic order, cheaper-after-expensive case, best-action-capacity fallback, zero-cost actions, stale/duplicate approval, export immutability. V2 adds an ILP optimizer under identical constraints and reports the greedy optimality gap when a solution is available.

### 5.6 What-if simulator (v1.5)
Input: one customer plus attribute overrides from a whitelist. Output: baseline probability, new probability, delta, changed factors. Derived features are recomputed with the shared feature function. Always labeled **"Model sensitivity, not a causal estimate of what an action would do."**

---

### 5.7 Numeric and rounding rules
Use `Decimal` for campaign gain and cost decisions; sort on *unrounded* gain, quantize stored value/gain/cost to cents with `ROUND_HALF_UP`, and recompute totals from the frozen stored assignments. `expected_saved_customers = sum(probability * assumed_save_rate)` for the selected assignments. Costs entered by analysts are all-in per-customer costs, including discounts; never derive cost from an action name. These are **assumptions, not measured causal effects**.

## 6. API contract (`/api/v1`, JSON, server-side session cookies)

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | /auth/login | public | Email + password, sets httpOnly cookie |
| POST | /auth/logout | any | Clears cookie |
| GET | /auth/me | any | Current user |
| GET | /batches/template | any | Strict CSV template and two synthetic example rows |
| POST | /batches | analyst | Upload CSV (multipart), validate, enqueue scoring |
| GET | /batches | any | List batches |
| GET | /batches/{id} | any | Status, counts, model version |
| GET | /batches/{id}/errors | analyst | Validation error report |
| POST | /batches/{id}/retry | analyst | Retry only failed batches, same pinned model |
| GET | /batches/{id}/summary | any | KPIs, probability histogram, tier counts, revenue at risk by contract |
| GET | /customers | any | Paginated list; filters: batch_id, tier, contract, search, sort |
| GET | /customers/{id} | any | Profile, prediction, history |
| GET | /customers/{id}/explanation | any | Full SHAP vector for the customer |
| GET | /actions | any | Action catalog |
| POST | /actions | analyst | Add catalog action |
| POST | /campaigns | analyst | Create draft |
| GET | /campaigns, /campaigns/{id} | any | List, detail |
| PUT | /campaigns/{id} | analyst | Edit draft (resets to draft) |
| POST | /campaigns/{id}/preview | analyst | Run selection |
| POST | /campaigns/{id}/approve | manager | Approve previewed campaign |
| POST | /campaigns/{id}/archive | analyst, manager | Archive an approved campaign |
| GET | /campaigns/{id}/export | any | CSV, only when approved |
| GET | /models/current | any | Model metadata, metrics, calibration curve, global SHAP |
| GET | /health, /ready | public | Liveness, readiness (DB, Redis, model loaded) |
| POST | /simulate | analyst | (v1.5) What-if |
| GET | /batches/{id}/segments | any | (v1.5) Segments |
| POST | /reports | any | (v1.5) CSV/PDF report job |

Conventions: Pydantic v2 schemas, cursor or page-based pagination (`page`, `page_size` max 100), errors as `{"error": {"code", "message", "details"}}`, OpenAPI is the source of truth for the frontend types (generated TypeScript client).

Pagination is `page` (starting at 1) and `page_size` (default 25, max 100); response `{items, total, page, page_size}`. Error envelope is `{"error":{"code","message","details"}}`; documented codes include `VALIDATION_ERROR`, `UNAUTHENTICATED`, `FORBIDDEN`, `CSRF_FAILED`, `NOT_FOUND`, `CONFLICT`, `RATE_LIMITED`, `MODEL_UNAVAILABLE`, `MODEL_VERSION_MISMATCH`, `LEASE_EXPIRED`, `DISPATCH_ERROR`.

Upload validation (strict): max 20 MB and 50,000 rows, required columns exactly as in 2.2, allowed value sets, types and ranges, no duplicate IDs. Parse UTF-8 (optional BOM) with all fields initially as strings, then validate typed values (reject implicit numeric notation); reject empty files and files with zero data rows. Any validation failure rejects the whole file, persists a `validation_failed` batch without customers, and produces an error report (first 100 errors); HTTP 422 includes `batch_id`. Extension `.csv` is required, content-type advisory.

---

## 7. Screens

| Screen | Release | Notes |
|---|---|---|
| Login | v1 | Email + password |
| Dashboard | v1 | Batch selector, KPI cards (customers, avg risk, high-risk count, revenue at risk), probability histogram, tier bar, revenue at risk by contract, top high-risk table |
| Batches | v1 | Upload with template download, status chips, error report |
| Customer explorer | v1 | Filterable, sortable table |
| Customer profile | v1 | Risk score, tier, key attributes, SHAP bar chart (up/down factors), history across batches |
| Campaigns list | v1 | Status, budget, expected gain |
| Campaign builder | v1 | Steps: basics and assumptions, actions, eligibility rules, preview, submit for approval |
| Campaign detail | v1 | Assumption panel, totals, assignments table, approve (manager), export |
| Model info | v1 | Version, metrics table, calibration curve, global importance, limitations text |
| What-if panel | v1.5 | Tab on the customer profile |
| Segments | v1.5 | Segment cards and comparison |
| Reports | v1.5 | Generate and download |

---

## 8. Security and roles
- Passwords hashed with argon2 (or bcrypt). Login rate-limited. Seed users come from a script, and there is no public sign-up.
- **Server-side sessions, not JWT.** `churnbrief_session` contains a random opaque 256-bit token (HttpOnly; SHA-256 stored in `sessions.token_hash`). `churnbrief_csrf` is JS-readable; SHA-256 stored in `sessions.csrf_hash`. `X-CSRF-Token` must match the CSRF cookie and its session hash on POST/PUT/PATCH/DELETE except login; also validate Origin or Referer against exact `WEB_ORIGIN`, returning 403 `CSRF_FAILED`. Use `Secure` in HTTPS, `SameSite=Lax` for shared-site subdomains; `SameSite=None; Secure` only if necessary and supported by browser policy. Set exact credentialed CORS origin, never wildcard. `SESSION_TTL_HOURS` defaults to 8 (absolute); logout revokes the DB session. Roles are FastAPI dependencies, never frontend-only.
- Rate-limit login to 5 failed attempts / 15 min per (email, IP) via Redis (429 `RATE_LIMITED`); no public signup; redact secrets, session tokens and full customer PII from logs; invalidate compromised sessions. For a cross-site Vercel-to-API configuration, test third-party-cookie browser restrictions or proxy the API under a shared site.
- Browser never talks to Postgres. CORS is restricted to the web origin.
- Upload handling: bounded streaming/multipart size, row caps, extension/content-type checks (not trusted alone), pandas with explicit dtypes, schema allow-list, no formulas or code evaluated. Protect CSV **exports** from spreadsheet formula injection by prefix-escaping cells beginning with `=`, `+`, `-`, `@`, tabs or control-leading variants where applicable; test exported files.
- Audit log entries for login, upload, preview, approve, export.
- Secrets only in `.env` (git-ignored), `.env.example` committed.
- Do not upload real personal data. The README says so.

## 9. Testing
- Unit: cleaning, feature function, eligibility evaluator, campaign math, all greedy constraint/fallback cases, deterministic tie-breaking and Decimal precision.
- Property tests: selection invariants (5.5).
- Contract test: training feature list equals serving feature list.
- API tests with a test database: auth/roles/CSRF, upload validation cases, scoring, campaign lifecycle, concurrent approval, stale preview and immutable exports.
- ML smoke test: model artifact SHA checks, schema parity, raw-score/calibrator compatibility, model artifact loads, predicts on a fixture, probabilities in [0, 1].
- Worker integration: double delivery, mid-chunk crash/restart, enqueue reconciliation, partial writes, pinned model version mismatch.
- Frontend: type-check, lint, plus 1-2 Playwright flows (upload to dashboard, create and approve campaign).
- CI: GitHub Actions running lint, tests and build.

## 10. Honesty and labeling rules
1. The campaign planner shows an **Assumptions** panel on every campaign view and export: margin, horizon, per-action save rate and cost.
2. Save rates are labeled **"Assumed, not measured."**
3. The what-if panel is labeled as model sensitivity, not causal.
4. Anything from the v2 uplift harness or simulated drift carries a **"Synthetic / simulated"** badge.
5. The Model info page states: single snapshot dataset, no temporal validation, public benchmark data.

## 11. Defaults I chose (change any of them)
- Two roles only; managers approve, analysts build. Both can export an approved campaign.
- Strict upload validation (reject the whole file).
- Risk tier thresholds 0.50 / 0.25, margin 0.30, horizon 12 months.
- One action per customer per campaign.
- Cookie-based auth instead of tokens in local storage.
## 12. Operational invariants and acceptance extensions (V1)

- **Batch identity:** The API pins `model_version_id` at batch creation. Every prediction must use that pinned model; a worker loading another model refuses the task with a recoverable version-mismatch error. No silent fallback to current model.
- **Idempotency:** A retry may upsert a prediction only for `(customer_id, model_version_id)` and the same batch model; it cannot write duplicates. Reprocessing deterministic chunks is acceptable. Progress is computed by authoritative distinct prediction count for this batch and pinned model, never incremented blindly on retry.
- **Completion:** A batch becomes `completed` only when the expected number of distinct customers have predictions under its pinned model version. `failed` is retryable by an analyst; `validation_failed` is terminal for that file. A successful worker claim increments `scoring_attempt`; manual retries clear transient errors, without changing rows or model version.
- **Dispatch recovery:** If DB commit succeeds but broker enqueue fails, batch stays `queued` and a reconciliation command re-enqueues it. Worker uses row locking or a compare-and-swap state claim to prevent concurrent scoring; stale `scoring` leases can be reclaimed, provided model version is unchanged.
- **Readiness:** `/health` is lightweight liveness. `/ready` verifies DB connectivity, model hash and pinned currently active version; Redis is required for batch-submit readiness, but a transient Redis outage need not disable read-only endpoints. Expose dependency-specific status rather than a generic crash.
- **Dataset truth:** A classic IBM Telco file has 7,043 rows; count only if the chosen input is exactly that file. No real timelines, observed treatment effects, or production drift claims.
- **Performance:** Benchmark on recorded hardware and dataset with p50/p95, do not promise 7k scoring under one minute or SHAP under 300 ms until measured. Cache or precompute SHAP if necessary.
- **Additional E2E checks:** budget skip continues; alternate eligible action works after capacity hit; stale preview cannot be approved; concurrent approvals result in one approval; worker crash/retry yields exactly the expected unique predictions; incorrect artifact version fails safely; CSRF rejection; CSV formula escaping; on a fresh Windows clone, the documented local service setup followed by `python scripts/run.py bootstrap` and `python scripts/run.py up` works from PowerShell.

## 13. Canonical batch claim and reconciliation contract (V1)

- `queued` is durable after customer insertion. Initial dispatch failure leaves it queued. A standalone Celery beat process dispatches `reconcile_batches` every 60 seconds to the single V1 worker. The reconciliation command is also available through `scripts/reconcile_batches.py`. Redis task IDs are informational, not authoritative locks.
- Claim transaction: `UPDATE upload_batches SET status='scoring', scoring_attempt=scoring_attempt+1, started_at=now(), lease_expires_at=now()+interval '5 minutes' WHERE id=:id AND status='queued' RETURNING ...`; zero rows means no claim. Each chunk renewal must use the **claimed attempt number** and state in its WHERE clause (fencing token). Stale workers must not write after a newer claim.
- Reconciliation re-enqueues queued rows older than 60 seconds and reclaims expired scoring leases. On expiry, invalidate the previous claim atomically, returning to `queued`, unless maximum attempts (`MAX_SCORING_ATTEMPTS`, default 3) is exceeded; then mark `failed`, `LEASE_EXPIRED`. Use the attempt counter as the fencing token and renew only for the active attempt.
- Scoring writes use a transaction that verifies active claim ownership before each chunk upsert; repeat delivery is safe due to unique `(customer_id, model_version_id)`. A task completes only if authoritative distinct scored-customer count equals `row_count` for the batch's pinned version. Never silently use a newer model.
- Version mismatch sets `failed` and `error_code='MODEL_VERSION_MISMATCH'`. Analyst retry is allowed after correct artifacts are restored; retry preserves customers, pinned version and existing predictions, clears errors and returns to `queued`. `validation_failed` is terminal.
- `models/CURRENT` is a **plain text pointer file** with the version string, not a symlink; `EXPECTED_MODEL_VERSION` must match. Immutable version directories are checksummed and verified by API and worker at startup. Model promotion uses controlled service restart; DB flag and filesystem pointer are not magically atomic and readiness must detect inconsistencies.
- Canonical API and worker health checks should clearly distinguish model mismatch, DB failure and Redis broker outage. Read-only routes may remain available during broker outage.
