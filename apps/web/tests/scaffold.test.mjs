import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const webRoot = path.resolve(import.meta.dirname, "..");

test("ChurnBrief web scaffold directories and M1 pages exist", () => {
  const expectedFiles = [
    "src/app/layout.tsx",
    "src/app/page.tsx",
    "src/app/login/page.tsx",
    "src/app/dashboard/page.tsx",
    "src/app/batches/page.tsx",
    "src/app/customers/page.tsx",
    "src/app/customers/[id]/page.tsx",
    "src/app/segments/page.tsx",
    "src/app/campaigns/page.tsx",
    "src/app/campaigns/new/page.tsx",
    "src/app/campaigns/compare/page.tsx",
    "src/app/campaigns/[id]/page.tsx",
    "src/app/model/page.tsx",
    "src/components/AppShell.tsx",
    "src/components/Providers.tsx",
    "src/components/campaigns/AssumptionsPanel.tsx",
    "src/components/campaigns/CampaignComparisonView.tsx",
    "src/components/campaigns/CampaignOutcomesPanel.tsx",
    "src/components/campaigns/CampaignPreviewResults.tsx",
    "src/components/forms/CampaignBuilderForm.tsx",
    "src/components/ui/Badges.tsx",
    "src/components/ui/States.tsx",
    "src/components/charts/ProbabilityHistogramChart.tsx",
    "src/components/charts/ContractExposureChart.tsx",
    "src/components/charts/ShapBarChart.tsx",
    "src/components/charts/CalibrationCurveChart.tsx",
    "src/components/charts/GlobalShapChart.tsx",
    "src/components/tables",
    "src/components/tables/BatchErrorReportPanel.tsx",
    "src/components/forms",
    "src/components/forms/BatchUploadPanel.tsx",
    "src/lib/labels.ts",
    "src/lib/format.ts",
    "src/lib/api/schema.d.ts",
    "src/lib/api/types.ts",
    "src/lib/api/client.ts",
    "src/lib/api/queries.ts",
  ];

  for (const rel of expectedFiles) {
    const fullPath = path.join(webRoot, rel);
    assert.equal(fs.existsSync(fullPath), true, `Missing path: ${rel}`);
  }
});

test("Honesty labels module defines required evidence and exposure terminology", () => {
  const labelsSource = fs.readFileSync(
    path.join(webRoot, "src/lib/labels.ts"),
    "utf8"
  );
  assert.match(labelsSource, /Predicted/);
  assert.match(labelsSource, /Assumed, not measured/);
  assert.match(labelsSource, /Calculated scenario/);
  assert.match(labelsSource, /Annualized revenue exposure/);
  assert.match(labelsSource, /Appearances across uploaded batches/);
  assert.match(labelsSource, /log-odds/);
});

test("Layout does not rely on remote Google font fetching for offline builds", () => {
  const layoutSource = fs.readFileSync(
    path.join(webRoot, "src/app/layout.tsx"),
    "utf8"
  );
  assert.equal(layoutSource.includes("next/font/google"), false);
});

test("Client bundle files never reference localStorage for auth tokens or default passwords", () => {
  const clientSource = fs.readFileSync(
    path.join(webRoot, "src/lib/api/client.ts"),
    "utf8"
  );
  const loginSource = fs.readFileSync(
    path.join(webRoot, "src/app/login/page.tsx"),
    "utf8"
  );
  assert.equal(clientSource.includes("localStorage"), false);
  assert.equal(loginSource.includes("change-me-"), false);
});

test("Batch upload client, polling hooks, and status labels meet M2 contract", () => {
  const labelsSource = fs.readFileSync(
    path.join(webRoot, "src/lib/labels.ts"),
    "utf8"
  );
  const clientSource = fs.readFileSync(
    path.join(webRoot, "src/lib/api/client.ts"),
    "utf8"
  );
  const queriesSource = fs.readFileSync(
    path.join(webRoot, "src/lib/api/queries.ts"),
    "utf8"
  );
  assert.match(labelsSource, /BATCH_STATUS_LABELS/);
  assert.match(labelsSource, /validation_failed/);
  assert.match(clientSource, /X-CSRF-Token/);
  assert.match(clientSource, /\/api\/v1\/batches\/template/);
  assert.match(clientSource, /\/errors\?format=csv/);
  assert.match(clientSource, /\/retry/);
  assert.match(queriesSource, /BATCH_POLL_INTERVAL_MS/);
  assert.match(queriesSource, /isBatchActive/);
  assert.match(queriesSource, /refetchInterval/);
});

test("Campaign client, labels, and eligibility whitelist meet M3 contract", () => {
  const labelsSource = fs.readFileSync(
    path.join(webRoot, "src/lib/labels.ts"),
    "utf8"
  );
  const clientSource = fs.readFileSync(
    path.join(webRoot, "src/lib/api/client.ts"),
    "utf8"
  );
  const queriesSource = fs.readFileSync(
    path.join(webRoot, "src/lib/api/queries.ts"),
    "utf8"
  );
  assert.match(labelsSource, /CAMPAIGN_STATUS_LABELS/);
  assert.match(labelsSource, /CAMPAIGN_LABELS/);
  assert.match(clientSource, /\/api\/v1\/campaigns/);
  assert.match(clientSource, /\/api\/v1\/campaigns\/compare/);
  assert.match(clientSource, /\/duplicate/);
  assert.match(clientSource, /\/return/);
  assert.match(clientSource, /\/report\.pdf/);
  assert.match(clientSource, /\/outcomes\/initialize/);
  assert.match(clientSource, /\/api\/v1\/batches\/preview/);
  assert.match(clientSource, /\/segments/);
  assert.match(clientSource, /\/api\/v1\/actions/);
  assert.match(clientSource, /\/export/);
  assert.match(queriesSource, /useApproveCampaignMutation/);
  assert.match(queriesSource, /useReturnCampaignMutation/);
  assert.match(queriesSource, /usePreviewCampaignMutation/);
  assert.match(queriesSource, /useDuplicateCampaignMutation/);
  assert.match(queriesSource, /useCampaignComparison/);
  assert.match(queriesSource, /useBatchSegments/);
  assert.match(queriesSource, /useCampaignOutcomes/);
});
