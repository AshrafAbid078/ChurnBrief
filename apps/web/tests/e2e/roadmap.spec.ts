import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

function readRepoEnvValue(key: string): string | undefined {
  if (process.env[key]) {
    return process.env[key];
  }
  const envPath = path.resolve(__dirname, "../../../../.env");
  if (!fs.existsSync(envPath)) {
    return undefined;
  }
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) {
      continue;
    }
    const eqIndex = trimmed.indexOf("=");
    if (eqIndex <= 0) {
      continue;
    }
    if (trimmed.slice(0, eqIndex).trim() === key) {
      return trimmed.slice(eqIndex + 1).trim();
    }
  }
  return undefined;
}

const analystPassword =
  readRepoEnvValue("DEMO_ANALYST_PASSWORD") ?? "change-me-analyst-password";
const managerPassword =
  readRepoEnvValue("DEMO_MANAGER_PASSWORD") ?? "change-me-manager-password";

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await expect(
    page.getByRole("heading", { name: "Sign in to ChurnBrief" })
  ).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

test.describe("Roadmap Items 2-5 End-to-End", () => {
  test("segments prefill campaign draft, manager returns with comment and downloads 1-page PDF, analyst tracks pilot outcomes", async ({
    page,
    browser,
  }) => {
    const pageErrors: string[] = [];
    const serverErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (res) => {
      if (res.status() >= 500) {
        serverErrors.push(`${res.status()} ${res.url()}`);
      }
    });

    await signIn(page, "analyst@churnbrief.local", analystPassword);

    // 1. Item 4: Customer Segments -> Open in Explorer -> Draft campaign
    await page.getByRole("link", { name: "Segments", exact: true }).click();
    await expect(page).toHaveURL(/\/segments/);
    await expect(
      page.getByRole("heading", { name: "Customer Segments" })
    ).toBeVisible();
    await expect(
      page.getByText("Annualized revenue exposure", { exact: false }).first()
    ).toBeVisible();

    const earlyCard = page.getByRole("article", {
      name: "High-Risk Early Month-to-Month",
    });
    await expect(earlyCard).toBeVisible();
    await earlyCard.getByRole("link", { name: "Open in Explorer" }).click();
    await expect(page).toHaveURL(/\/customers\?.*tier=high.*min_tenure=0.*max_tenure=12/);
    await expect(
      page.getByRole("heading", { name: "Customer Risk Explorer" })
    ).toBeVisible();

    await page.goto("/segments");
    await page
      .getByRole("article", { name: "High-Risk Early Month-to-Month" })
      .getByRole("link", { name: "Draft campaign" })
      .click();
    await expect(page).toHaveURL(/\/campaigns\/new\?.*segment=high_risk_mtm_early/);
    await expect(
      page.getByText(/Pre-filled from segment/i)
    ).toBeVisible();
    const minimumRisk = page.getByLabel("Min churn probability (0 to 1)");
    await expect(minimumRisk).toHaveValue("0.5");
    await expect(page.getByLabel("Eligibility field").first()).toHaveValue("Contract");
    await expect(page.getByLabel("Eligibility field").nth(1)).toHaveValue("tenure");

    const campaignName = `Roadmap Review Plan ${Date.now()}`;
    await page.getByLabel("Campaign name").fill(campaignName);
    await page.getByLabel("Budget (USD)").fill("500.00");
    // Keep pilot assignments available with the compact CI model and the demo model.
    await minimumRisk.fill("0.000");
    await page.getByLabel("Cost / customer ($)").first().fill("0.01");
    await page.getByLabel(/^Save rate/).first().fill("1.00");
    await page.getByRole("button", { name: "Save & run preview" }).click();
    await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]+$/);
    await expect(page.getByRole("region", { name: "Frozen campaign assignments table" }))
      .toBeVisible();
    const campaignId = page.url().split("/").pop()!;

    // 2. Item 2: Manager returns preview with comment -> analyst edits & re-previews -> manager approves & downloads 1-page PDF
    const managerCtx = await browser.newContext({
      viewport: { width: 1440, height: 900 },
    });
    const managerPage = await managerCtx.newPage();
    managerPage.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(managerPage, "manager@churnbrief.local", managerPassword);
    await managerPage.goto(`/campaigns/${campaignId}`);
    await managerPage
      .getByRole("button", { name: "Return with comment" })
      .click();
    await managerPage
      .getByLabel("Manager feedback comment")
      .fill("Reduce budget to $250 and re-preview.");
    await managerPage.getByRole("button", { name: "Confirm return" }).click();
    await expect(
      managerPage.getByRole("status", { name: "Manager return feedback" })
    ).toContainText("Reduce budget to $250 and re-preview.");
    await expect(
      managerPage.getByText("Draft", { exact: true }).first()
    ).toBeVisible();

    // Analyst sees feedback, edits budget, re-previews
    await page.reload();
    await expect(
      page.getByRole("status", { name: "Manager return feedback" })
    ).toContainText("Reduce budget to $250 and re-preview.");
    await page.getByRole("button", { name: "Edit campaign" }).click();
    await page.getByLabel("Budget (USD)").fill("250.00");
    await page.getByRole("button", { name: "Save edits & re-preview" }).click();
    await expect(
      page.getByText("Previewed", { exact: true }).first()
    ).toBeVisible();

    // Manager approves and downloads 1-page PDF report
    await managerPage.reload();
    await managerPage.getByRole("button", { name: "Approve campaign" }).click();
    await expect(
      managerPage.getByText("Approved Snapshot Locked")
    ).toBeVisible();

    const pdfLink = managerPage.getByRole("link", {
      name: "Download 1-page PDF",
    });
    await expect(pdfLink).toBeVisible();
    const [pdfDownload] = await Promise.all([
      managerPage.waitForEvent("download"),
      pdfLink.click(),
    ]);
    expect(pdfDownload.suggestedFilename()).toBe(
      `campaign-${campaignId}-approved-summary.pdf`
    );
    const pdfBuf = fs.readFileSync(await pdfDownload.path());
    expect(pdfBuf.subarray(0, 8).toString("ascii")).toBe("%PDF-1.4");
    expect(pdfBuf.toString("latin1")).toContain("Assumed, not measured");
    expect(pdfBuf.toString("latin1")).toContain("Calculated scenario");

    // 3. Item 5: Analyst initializes pilot outcome tracking & records an outcome
    await page.reload();
    const outcomesPanel = page.getByRole("region", {
      name: "Campaign pilot outcome tracking",
    });
    await expect(outcomesPanel).toBeVisible();
    await outcomesPanel
      .getByRole("button", { name: "Initialize pilot tracking" })
      .click();
    await expect(outcomesPanel.getByText("Treatment Cohort")).toBeVisible();
    await expect(outcomesPanel.getByText(/Holdout Cohort/i)).toBeVisible();
    await expect(
      outcomesPanel.getByRole("link", { name: "Export outcomes CSV" })
    ).toBeVisible();

    // Record follow-up outcome on first visible row
    const firstOutcomeSelect = outcomesPanel
      .getByLabel(/Follow-up outcome for/i)
      .first();
    await firstOutcomeSelect.selectOption("retained");
    await outcomesPanel.getByRole("button", { name: "Save" }).first().click();
    await expect(
      outcomesPanel.getByText(/1 followed up/i).first()
    ).toBeVisible();

    await managerCtx.close();
    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(serverErrors, `Server 5xx errors: ${serverErrors.join("; ")}`).toEqual(
      []
    );
  });

  test("CSV import preview maps renamed columns, flags exact repeat uploads, and submits strictly", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(page, "analyst@churnbrief.local", analystPassword);
    await page.goto("/batches");
    await expect(
      page.getByRole("heading", { name: "Upload Customer CSV Batch" })
    ).toBeVisible();

    const uniqueId = `PREV-${Date.now()}`;
    const mappedCsv = [
      "acct_id,gender,SeniorCitizen,Partner,Dependents,tenure,PhoneService,MultipleLines,InternetService,OnlineSecurity,OnlineBackup,DeviceProtection,TechSupport,StreamingTV,StreamingMovies,Contract,PaperlessBilling,PaymentMethod,monthly_fee,TotalCharges",
      `${uniqueId},Female,0,Yes,No,4,Yes,No,Fiber optic,No,No,No,No,Yes,Yes,Month-to-month,Yes,Electronic check,92.50,370.00`,
    ].join("\n");

    await page.locator("#batch-csv-input").setInputFiles({
      name: `mapped-${Date.now()}.csv`,
      mimeType: "text/csv",
      buffer: Buffer.from(mappedCsv, "utf8"),
    });

    // Preview detects unmapped columns
    await page.getByRole("button", { name: "Preview & map columns" }).click();
    const previewPanel = page.getByRole("region", {
      name: "CSV import preview",
    });
    await expect(previewPanel).toBeVisible();
    await expect(previewPanel.getByText(/validation error/i)).toBeVisible();

    // Map customerID -> acct_id and MonthlyCharges -> monthly_fee and re-validate
    await previewPanel.getByLabel("Map column customerID").selectOption("acct_id");
    await previewPanel
      .getByLabel("Map column MonthlyCharges")
      .selectOption("monthly_fee");
    await previewPanel
      .getByRole("button", { name: /Apply mapping/i })
      .click();
    await expect(previewPanel.getByText("Valid — ready to submit")).toBeVisible();

    // Submit mapped CSV for strict validation & scoring
    await page
      .getByRole("button", { name: "Submit mapped CSV for scoring" })
      .click();
    await expect(page.getByText(/Batch (queued|completed):/i)).toBeVisible();

    // Selecting the exact same CSV again flags exact repeat upload via checksum
    await page.locator("#batch-csv-input").setInputFiles({
      name: `mapped-repeat-${Date.now()}.csv`,
      mimeType: "text/csv",
      buffer: Buffer.from(mappedCsv, "utf8"),
    });
    await page.getByRole("button", { name: "Preview & map columns" }).click();
    await expect(
      page.getByRole("alert", { name: "Duplicate file warning" })
    ).toBeVisible();

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
  });
});
