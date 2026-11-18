# ChurnBrief: APPLICATION_FLOW.md (Revised)

Companion documents: `DESIGN.md` and `system-arch.md`. All business actions go through FastAPI; the UI never directly accesses PostgreSQL. All probabilities are **Predicted**, save rates and margins are **Assumed**, and campaign gains are **Calculated scenarios**, never verified causal effects.

## 1. Roles and permissions

| Capability | Analyst | Manager |
|---|---|---|
| View dashboard, customer profiles, campaigns, model info | Yes | Yes |
| Upload and score batches | Yes | No |
| Create, edit, preview campaigns / add catalog actions | Yes | No |
| Approve previewed campaigns | No | Yes |
| Export approved campaigns | Yes | Yes |

All checks happen in backend dependencies and services. Frontend role-based UI visibility is not an authorization boundary.

## 2. Flow A: authentication

1. User opens `/login` if unauthenticated. `POST /api/v1/auth/login` verifies credentials with rate limiting, sets a Secure (production), HttpOnly auth cookie and returns 204.
2. API also issues a frontend-accessible CSRF token bound to the session; frontend attaches it to all authenticated state-changing requests. Server validates token and request origin.
3. Web calls `GET /api/v1/auth/me`, caches role in UI state, then loads the dashboard.
4. Expired/invalid session returns 401, clears local UI state and redirects to login; valid session without permission returns 403, displaying a role restriction. `POST /auth/logout` invalidates the session as designed and clears cookie.

## 3. Flow B: upload and score (analyst)

```mermaid
sequenceDiagram
  participant U as Analyst
  participant W as Next.js
  participant A as FastAPI
  participant DB as Postgres
  participant Q as Redis/Celery
  participant K as Worker
  U->>W: Choose strict-template CSV
  W->>A: POST /batches (cookie + CSRF)
  A->>A: Enforce size, rows, allowlisted schema, typed values
  alt Invalid
    A->>DB: Persist validation_failed batch + error report (no customers)
    A-->>W: 422 + batch_id, error summary and report
    W-->>U: Show errors, no customer writes
  else Valid
    A->>DB: Transaction: insert batch queued + customers + pinned model
    DB-->>A: Commit
    A->>Q: Attempt enqueue batch id
    Note over A,Q: Recovery scanner repairs commit/enqueue gap
    A-->>W: 202 batch_id, queued
    Q->>K: Deliver task (may happen >1 time)
    K->>DB: Atomically claim batch and verify pinned model
    loop Chunks of 1,000
      K->>K: raw score -> calibrator -> SHAP top five
      K->>DB: Idempotent upsert predictions
    end
    K->>DB: Verify distinct count, mark completed
    W->>A: GET /batches/{id} (poll 2-3s)
    A-->>W: progress, status, error code
    W-->>U: View completed batch dashboard
  end
```

### State machine

```mermaid
stateDiagram-v2
  [*] --> validating
  validating --> validation_failed: invalid input
  validating --> queued: committed batch and rows
  queued --> scoring: worker claim
  scoring --> completed: expected predictions verified
  scoring --> failed: task error / lease expired
  queued --> failed: terminal dispatch/config error
  failed --> queued: analyst retry (same pinned model)
```

**Semantics:** invalid uploads persist a `validation_failed` batch and error report, but no customers; HTTP 422 includes the `batch_id`. `queued` is durable even when initial enqueue fails; `reconcile_batches` resubmits unclaimed jobs. Duplicate delivery cannot produce duplicate predictions because writes upsert on `(customer_id, model_version_id)` and scoring claims are exclusive. Progress is the DB distinct prediction count for this batch and its pinned model. Partial results survive worker crash; the retry reuses/upserts them. A model-version mismatch sets batch `failed` with `MODEL_VERSION_MISMATCH`; analyst retries only after restoring the pinned model. Never substitute the latest model.

## 4. Flow C: dashboard and customer investigation

1. Dashboard selects the latest completed batch; a batch selector supports earlier uploads.
2. `GET /batches/{id}/summary` returns counts, risk tiers, histogram and **annualized revenue exposure** (`P(churn) * MonthlyCharges * 12`), clearly not verified lost revenue or profit.
3. Tier/contract filters open the customer explorer (`GET /customers` with `batch_id`, filters and pagination).
4. Customer profile combines `GET /customers/{id}` and `/explanation`, showing raw-model SHAP contribution direction and **calibrated** churn probability. SHAP values are *not* percentage-point changes in calibrated risk.
5. If `external_id` appears across uploads, label the section **Appearances across uploaded batches**. Do not show a real behavior timeline or claim longitudinal data.
6. Loading, empty, and model-unavailable states are distinct. Read-only pages can remain available during temporary Redis outages.

## 5. Flow D: campaign build, preview, approve, export

```mermaid
stateDiagram-v2
  [*] --> draft: POST /campaigns
  draft --> draft: PUT edits (revision++)
  draft --> previewed: POST /preview (freeze inputs + assignments)
  previewed --> draft: PUT edits (invalidate preview)
  previewed --> previewed: POST /preview (new snapshot)
  previewed --> approved: POST /approve manager + transaction
  approved --> archived: archive
  archived --> [*]
```

1. **Basics (analyst):** select a **completed** batch and pinned model; enter budget, margin, horizon, minimum churn probability. Show `Assumed, not measured` label for editable save rates.
2. **Actions:** copy catalog costs/save rates into campaign-owned snapshot. User may edit cost and save rate per campaign, choose eligible conditions and `max_customers`. Changing catalog defaults later does not change a preview.
3. **Eligibility:** whitelist field/operator/value combinations, type-check inputs and reject unsupported conditions. Never generate raw SQL from user-supplied operators.
4. **Preview:** `POST /campaigns/{id}/preview` evaluates every eligible customer/action pair; positive expected gain only. Deterministic greedy sort selects no more than one action per customer, obeys action capacities and `sum(cost) <= budget`. When a candidate is over budget, **skip it and continue**. If an action fills up, consider other eligible actions for unassigned customers. Save `preview_revision`, canonical input hash, `selection_run_id`, frozen assignments and recalculated totals in one transaction.
5. **Presentation:** display targeted customers, spend, remaining budget, scenario expected net gain, expected saved customers, and an assignment table. Distinguish **Predicted** churn risk, **Assumed** save rate/customer value, and **Calculated** budget allocation. No actual action effectiveness is asserted.
6. **Edit:** any change to budget, actions, eligibility, margin, horizon or targeted batch increments revision, clears preview snapshot and assignments, and returns campaign to draft. Analyst must re-preview.
7. **Approve:** manager calls `POST /campaigns/{id}/approve`. Server locks the campaign row, verifies `previewed` state and `preview_revision == revision`, validates canonical hash, completed pinned batch/model, assignments and totals, writes status/audit atomically. Stale preview or second concurrent approval returns 409; analyst gets 403.
8. **Export:** `GET /campaigns/{id}/export` only succeeds for `approved`. CSV contains frozen assignments plus explicit assumption metadata; every value that could trigger spreadsheet formulas is escaped. Approved campaigns are immutable; archive is the only allowed lifecycle change.

**Example scenario math:** `customer_value = MonthlyCharges * margin * horizon_months`, `expected_gain = P(churn) * assumed_save_rate * customer_value - action_cost`, `expected_saved = P(churn) * assumed_save_rate`. Positive calculated gain is not an observed treatment effect.

## 6. Flow E: model information

`GET /models/current` shows immutable version, training date, final untouched-test metrics (including PR-AUC, Brier, log loss and lift), calibration curve, global SHAP, model family and explicit limitations: 7,043-row static benchmark, random split, no true longitudinal record, no temporal drift or measured uplift. If LR wins, explain its coefficient-based effects rather than assuming CatBoost-only SHAP assets.

## 7. Flow F: what-if (V1.5 only)

1. Analyst opens What-if tab and changes permitted features (e.g. Contract, TechSupport, PaymentMethod).
2. `POST /simulate` recomputes shared derived features and returns original/new calibrated risk, delta and explanation.
3. Banner: **Model sensitivity only. Not a causal estimate of what changing a contract or granting a discount would do.**

## 8. Flow G: segments and reports (V1.5 only)

- `GET /batches/{id}/segments` returns descriptive cluster profiles based on static customer attributes.
- `POST /reports` creates report job; worker creates CSV/PDF in a protected destination; authorized user downloads after status is completed. Use temporary download links or authenticated streaming and expire old files.

## 9. Errors and empty states

| Situation | API / UI behavior |
|---|---|
| No batches | Dashboard empty state, analyst upload CTA, manager informative note |
| Invalid CSV | 422 with row/column errors, downloadable bounded report, no customer rows |
| Batch queued/scoring | Status + progress; no dashboard for unfinished batch |
| Redis unavailable after DB commit | Batch remains queued, reconciliation/Retry dispatch; show processing delay |
| Worker crash / repeated delivery | Reclaim lease, idempotent retries, no duplicate predictions |
| Loaded model does not match batch | Block task with recoverable version mismatch, no silent rescoring |
| API model unavailable | `/ready` reflects failure; scoring 503, clear UI maintenance notice |
| Campaign preview selects zero | Explain no eligible customers, no positive gain, or insufficient budget |
| Stale preview / double approve | 409: preview again or already approved |
| 401 / 403 / CSRF failure | Login redirect / forbidden message / explicit security failure |
| Network error | Retry control, no silent failure |

## 10. V1 acceptance checks

1. From a clean Windows clone, start the documented local services, run `python scripts/run.py bootstrap` in PowerShell to prepare the data, model, database, and users, then run `python scripts/run.py up` and open the app in the browser.
2. Analyst uploads the exact classic Telco dataset and receives a completed batch containing 7,043 unique customers and 7,043 version-attributed predictions.
3. Dashboard KPIs match independent SQL aggregates; annualized exposure is labeled accurately.
4. Customer profile shows calibrated probability, tier and correctly described raw-score SHAP factors.
5. Malformed CSV rejected with actionable error report and **zero persisted customer rows** from that failed request.
6. Greedy selection respects budget and action capacities; an unaffordable candidate does not prevent consideration of later affordable candidates; alternate actions remain eligible.
7. Analyst previews, manager approves, CSV exports frozen assumptions and assignments; analyst cannot approve.
8. Editing after preview invalidates approval eligibility until re-preview; two concurrent approval requests yield one successful state transition and one 409.
9. Duplicate or interrupted Celery jobs yield exactly one prediction per customer/version; partial work is safely retried and batch count remains accurate.
10. A queued batch is eventually dispatched after initial broker failure via explicit reconciliation; an incorrect worker model never changes its pinned version.
11. CSRF, authorization, and CSV formula-injection tests pass.
12. Final model artifact manifest hashes and API/worker loaded version agree; final benchmark metrics were computed only once on the untouched test set.

## Canonical failure and security details

- Login uses opaque server-side session cookie `churnbrief_session` and JS-readable CSRF cookie `churnbrief_csrf`, not JWT. Except login, authenticated write requests require the matching `X-CSRF-Token`, server session hash verification and exact Origin/Referer validation. Logout revokes the session.
- A validation failure persists `validation_failed` with a bounded report and **no customers**; `validating` is never persisted. Failed scoring can be retried via `POST /batches/{id}/retry`; pinned model version remains unchanged.
- Redis dispatch failure does not roll back a committed `queued` batch; a 60-second worker reconciliation repairs it. Scoring claims use atomic attempt-fenced leases renewed after each chunk; a reclaimed stale worker cannot write.
- Analyst can download the strict template at `GET /batches/template` and can retry only `failed`, not `validation_failed`, batches. CSV exports escape spreadsheet-formula-leading values.
