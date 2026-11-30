# ChurnBrief product roadmap

All five roadmap items have working first versions at migration `0003_roadmap_review_outcomes`.

## Start an agent session

Paste the [single-agent roadmap prompt](build-prompt.md#single-agent-roadmap-prompt) into a coding agent opened at the repository root. Name a specific follow-up or select release verification.

The [project instructions](../AGENTS.md#read-order-and-source-of-truth) define the reading order and handoff rules. Use the implementation starting points below to find the existing code and tests for the selected item.

## Release verification

- Verify migration `0003_roadmap_review_outcomes`, the production build, and all local tests.
- Check the release commit on the [GitHub Actions CI workflow](https://github.com/AshrafAbid078/ChurnBrief/actions/workflows/ci.yml). Hosted browser smoke covers uploads, campaign workflows, and the roadmap features.

## 1. Campaign Comparison — Done (v1 implemented, local verification passed)

Let an analyst duplicate a campaign into a new draft, change the budget or action assumptions, and run both previews. Show spend, customers reached, assignment counts by action, and calculated net gain side by side.

**First version is ready when**

- [x] An analyst can duplicate a campaign and edit the copy independently.
- [x] Two completed previews can be compared when they share a batch and pinned model version. If either preview is missing or stale, the screen identifies which campaign needs another preview.
- [x] A manager can open either campaign from the comparison and approve it through the existing approval flow.
- [x] Save rates and costs carry the **Assumed, not measured** label. Net gain carries the **Calculated scenario** label.

Implemented via `POST /api/v1/campaigns/{id}/duplicate`, `GET /api/v1/campaigns/compare`, `/campaigns/compare`, and duplicate/compare actions on `/campaigns` and `/campaigns/[id]`. Verified by 61 API tests (including duplicate RBAC/CSRF and comparison tests), 6 web static tests, 58 ML tests, lint/typecheck, Next.js production build, and Playwright E2E (`m3.spec.ts` 3/3). See the [project handoff](../AGENTS.md#2026-11-30-roadmap-1-campaign-comparison).

A follow-up can show the break-even save rate for each action under the campaign's current cost and value assumptions.

## 2. Manager review and reports — Done (local verification passed)

Let managers return a preview with a comment. Keep an audit entry and require a fresh preview after an analyst changes campaign inputs. Generate a one-page PDF from the approved snapshot with the budget, action totals, assumptions, model version, and approval details. See the [report flow](APPLICATION_FLOW.md#8-flow-g-segments-and-reports-v15-only).

Implemented via `POST /api/v1/campaigns/{id}/return`, `GET /api/v1/campaigns/{id}/report.pdf`, migration `0003_roadmap_review_outcomes`, and manager return / 1-page PDF UI on `/campaigns/[id]`. Verified by API integration tests and Playwright E2E (`roadmap.spec.ts`).

## 3. CSV import preview — Done (local verification passed)

Let analysts map source columns to the Telco schema and review invalid rows before submitting for scoring. Use the file checksum to flag an exact repeat upload. Verify that previewing a file creates no scored batch and that the final submission still goes through the existing strict validation.

Implemented via `POST /api/v1/batches/preview`, optional `column_mapping` support on `POST /api/v1/batches`, and interactive mapping + duplicate-checksum preview UI in `BatchUploadPanel`. Verified by API integration tests (including zero-DB-write assertion) and Playwright E2E (`roadmap.spec.ts`).

## 4. Customer segments — Done (named segments implemented, local verification passed)

Start with named groups based on contract type, tenure, and predicted risk. Show group size and annualized revenue exposure. Let analysts open the matching customers in the Explorer and carry the segment filters into a campaign draft. The design also describes [K-Means segmentation](DESIGN.md#34b-segmentation-v15) as a later option.

Implemented via `GET /api/v1/batches/{id}/segments`, tenure/multi-contract filters on `GET /api/v1/customers`, `/segments` page, and segment prefill into `/campaigns/new`. Verified by API integration tests and Playwright E2E (`roadmap.spec.ts`). K-Means clustering remains a later option.

## 5. Campaign outcome tracking — Done (local verification passed)

For a real retention pilot, record who was assigned an offer, who was contacted, who accepted, and whether they churned within a defined follow-up period. Capture the relevant dates and preserve campaign and model version attribution. Where feasible, assign a randomized holdout group before outreach to estimate the effect on retention. The [IBM benchmark](model-report.md#5-known-limitations) supplies a static snapshot, so this work depends on pilot data.

Implemented via `campaign_outcomes` (`0003_roadmap_review_outcomes`), `/api/v1/campaigns/{id}/outcomes/{initialize,export}` + `GET`/`PATCH` endpoints, and `CampaignOutcomesPanel` on approved campaigns with seeded randomized treatment/holdout cohorts, holdout outreach guards, and static-benchmark disclaimers. Verified by API integration tests and Playwright E2E (`roadmap.spec.ts`).

Cohort rates and observed retention lift use dated follow-ups from pilot initialization through the configured deadline. Other records remain available in the outcome list and export.

## Implementation starting points

| Selected item | Read first |
|---|---|
| Release verification | [Release acceptance](build-prompt.md#p13-hardening-and-v1-release), [CI workflow](../.github/workflows/ci.yml), [Windows setup](../README.md#windows-setup) |
| Campaign Comparison | [Campaign flow](APPLICATION_FLOW.md#5-flow-d-campaign-build-preview-approve-export), [campaign service](../apps/api/app/modules/campaigns/service.py), [campaign UI](../apps/web/src/app/campaigns), [campaign API tests](../apps/api/tests/test_campaigns_api.py) |
| Manager review and reports | [Campaign service](../apps/api/app/modules/campaigns/service.py), [audit log](../apps/api/app/core/audit.py), [report flow](APPLICATION_FLOW.md#8-flow-g-segments-and-reports-v15-only) |
| CSV import preview | [Batch ingestion](../apps/api/app/modules/batches/ingest.py), [CSV validation](../ml/src/churnbrief_ml/validation.py), [upload form](../apps/web/src/components/forms/BatchUploadPanel.tsx), [upload tests](../apps/api/tests/test_batches_upload.py) |
| Customer segments | [Customer queries](../apps/api/app/modules/customers/service.py), [Customer Explorer](../apps/web/src/app/customers), [segment design](DESIGN.md#34b-segmentation-v15) |
| Campaign outcome tracking | [Campaign models](../apps/api/app/modules/campaigns/models.py), [model limitations](model-report.md#5-known-limitations), [database migrations](../apps/api/alembic/versions) |
