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
    const k = trimmed.slice(0, eqIndex).trim();
    if (k === key) {
      return trimmed.slice(eqIndex + 1).trim();
    }
  }
  return undefined;
}

const analystPassword =
  readRepoEnvValue("DEMO_ANALYST_PASSWORD") ?? "change-me-analyst-password";
const managerPassword =
  readRepoEnvValue("DEMO_MANAGER_PASSWORD") ?? "change-me-manager-password";
const screenshotDir = process.env.E2E_SCREENSHOT_DIR;

const TELCO_HEADER = [
  "customerID",
  "gender",
  "SeniorCitizen",
  "Partner",
  "Dependents",
  "tenure",
  "PhoneService",
  "MultipleLines",
  "InternetService",
  "OnlineSecurity",
  "OnlineBackup",
  "DeviceProtection",
  "TechSupport",
  "StreamingTV",
  "StreamingMovies",
  "Contract",
  "PaperlessBilling",
  "PaymentMethod",
  "MonthlyCharges",
  "TotalCharges",
].join(",");

function buildValidTelcoCsv(rowCount = 25): string {
  const rows = [TELCO_HEADER];
  for (let i = 1; i <= rowCount; i += 1) {
    const padded = String(i).padStart(4, "0");
    if (i % 3 === 1) {
      // High-risk month-to-month fiber customer
      rows.push(
        `P10-E2E-${padded},Female,1,No,No,${Math.min(i, 4)},Yes,No,Fiber optic,No,No,No,No,Yes,Yes,Month-to-month,Yes,Electronic check,98.50,${(98.5 * Math.min(i, 4)).toFixed(2)}`
      );
    } else if (i % 3 === 2) {
      // Medium-risk DSL one-year customer
      rows.push(
        `P10-E2E-${padded},Male,0,Yes,No,${12 + i},Yes,Yes,DSL,Yes,No,No,No,No,No,One year,Yes,Mailed check,59.25,${(59.25 * (12 + i)).toFixed(2)}`
      );
    } else {
      // Low-risk long-tenure two-year customer
      rows.push(
        `P10-E2E-${padded},Female,0,Yes,Yes,${36 + i},Yes,Yes,DSL,Yes,Yes,Yes,Yes,No,No,Two year,No,Bank transfer (automatic),64.10,${(64.1 * (36 + i)).toFixed(2)}`
      );
    }
  }
  return `${rows.join("\n")}\n`;
}

function buildInvalidTelcoCsv(): string {
  return [
    TELCO_HEADER,
    "P10-BAD-0001,Female,0,Yes,No,5,Yes,No,Fiber optic,No,No,No,No,No,No,Weekly,Yes,Electronic check,85.00,425.00",
    "P10-BAD-0002,Male,0,No,No,12,Yes,No,DSL,Yes,No,No,No,No,No,One year,No,Mailed check,-15.00,100.00",
    "",
  ].join("\n");
}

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

test.describe("M2 End-to-End Upload & Scoring Flow", () => {
  test("analyst downloads template, inspects invalid CSV error report & CSV download, uploads valid CSV through live worker scoring to completed dashboard, and polling stops on terminal state", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    const serverErrors: string[] = [];
    const unexpectedConsoleErrors: string[] = [];
    let isSignedInPhase = false;
    let allowExpectedValidationErrorConsole = false;

    page.on("pageerror", (err) => {
      pageErrors.push(err.message);
    });
    page.on("response", (response) => {
      if (response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        isSignedInPhase &&
        !allowExpectedValidationErrorConsole
      ) {
        unexpectedConsoleErrors.push(msg.text());
      }
    });

    await signIn(page, "analyst@churnbrief.local", analystPassword);
    isSignedInPhase = true;

    // 1. Navigate to /batches and verify strict CSV template download endpoint
    await page.getByRole("link", { name: "Batches", exact: true }).click();
    await expect(page).toHaveURL(/\/batches/);
    await expect(
      page.getByRole("heading", { name: "Uploaded Batches" })
    ).toBeVisible();

    const templateLink = page.getByRole("link", {
      name: "Download CSV template",
    });
    await expect(templateLink).toBeVisible();
    const templateHref = await templateLink.getAttribute("href");
    expect(templateHref).toBeTruthy();
    const templateRes = await page.request.get(templateHref!);
    expect(templateRes.status()).toBe(200);
    expect(templateRes.headers()["content-type"]).toContain("text/csv");
    const templateBody = await templateRes.text();
    expect(templateBody).toContain("customerID,gender,SeniorCitizen");

    // 2. Upload invalid CSV -> 422 validation_failed, error table + CSV download, disabled dashboard
    const invalidFilename = "p10-e2e-invalid.csv";
    allowExpectedValidationErrorConsole = true;
    await page.locator("#batch-csv-input").setInputFiles({
      name: invalidFilename,
      mimeType: "text/csv",
      buffer: Buffer.from(buildInvalidTelcoCsv(), "utf8"),
    });
    await page.getByRole("button", { name: "Upload and score CSV" }).click();

    await expect(
      page.getByText(`Validation failed for ${invalidFilename}`, { exact: false })
    ).toBeVisible();
    await expect(
      page.getByText("Zero customer rows were persisted from this invalid upload.").first()
    ).toBeVisible();

    const errorReportSection = page.getByRole("region", {
      name: "Validation error report",
    });
    await expect(errorReportSection).toBeVisible();
    await expect(errorReportSection.getByText("Contract", { exact: true })).toBeVisible();
    await expect(
      errorReportSection.getByText("MonthlyCharges", { exact: true })
    ).toBeVisible();
    allowExpectedValidationErrorConsole = false;

    const errorsCsvLink = errorReportSection.getByRole("link", {
      name: "Download errors CSV",
    });
    await expect(errorsCsvLink).toBeVisible();
    const errorsCsvHref = await errorsCsvLink.getAttribute("href");
    expect(errorsCsvHref).toContain("/errors?format=csv");
    const errorsCsvRes = await page.request.get(errorsCsvHref!);
    expect(errorsCsvRes.status()).toBe(200);
    expect(errorsCsvRes.headers()["content-type"]).toContain("text/csv");
    const errorsCsvText = await errorsCsvRes.text();
    expect(errorsCsvText).toContain("Contract");
    expect(errorsCsvText).toContain("MonthlyCharges");

    const invalidRow = page
      .locator("tbody tr")
      .filter({ hasText: invalidFilename })
      .first();
    await expect(invalidRow).toBeVisible();
    await expect(invalidRow.getByText("Validation failed")).toBeVisible();
    await expect(invalidRow.getByText("0 rows persisted")).toBeVisible();
    await expect(
      invalidRow.getByRole("button", { name: "Open dashboard" })
    ).toBeDisabled();
    await expect(
      invalidRow.getByRole("button", { name: "Retry scoring" })
    ).toHaveCount(0);

    // Desktop screenshot with validation report visible + zero overflow check
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    if (screenshotDir) {
      fs.mkdirSync(screenshotDir, { recursive: true });
      await page.screenshot({
        path: path.join(screenshotDir, "batches-invalid-desktop.png"),
        fullPage: true,
      });
    }

    // Mobile overflow + screenshot check
    await page.setViewportSize({ width: 390, height: 844 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "batches-mobile.png"),
        fullPage: true,
      });
    }
    await page.setViewportSize({ width: 1440, height: 900 });

    // Close validation report before uploading valid CSV
    await errorReportSection
      .getByRole("button", { name: "Close validation error report" })
      .click();
    await expect(errorReportSection).toHaveCount(0);

    // 3. Upload valid CSV -> live Celery worker scores to Completed via automatic polling
    const validFilename = "p10-e2e-valid.csv";
    await page.locator("#batch-csv-input").setInputFiles({
      name: validFilename,
      mimeType: "text/csv",
      buffer: Buffer.from(buildValidTelcoCsv(25), "utf8"),
    });
    await page.getByRole("button", { name: "Upload and score CSV" }).click();

    await expect(
      page.getByText(new RegExp(`Batch (queued|completed): ${validFilename.replace(".", "\\.")}`))
    ).toBeVisible();

    const validRow = page
      .locator("tbody tr")
      .filter({ hasText: validFilename })
      .first();
    await expect(validRow).toBeVisible();

    // Wait for automatic polling (no page reload!) to observe live Celery scoring completion
    await expect(validRow.getByText("Completed", { exact: true })).toBeVisible({
      timeout: 30_000,
    });
    await expect(
      page.getByText(`Batch completed: ${validFilename}`, { exact: false })
    ).toBeVisible();
    await expect(validRow.getByText("25 / 25")).toBeVisible();
    await expect(
      page.getByText("All listed batches are in terminal states; polling is paused.")
    ).toBeVisible();

    // 4. Confirm polling actually stops once all batches are terminal
    let batchPollCountAfterTerminal = 0;
    const pollCounter = (req: { url: () => string; method: () => string }) => {
      if (
        req.method() === "GET" &&
        new URL(req.url()).pathname === "/api/v1/batches"
      ) {
        batchPollCountAfterTerminal += 1;
      }
    };
    page.on("request", pollCounter);
    await page.waitForTimeout(3_600);
    page.off("request", pollCounter);
    expect(batchPollCountAfterTerminal).toBe(0);

    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "batches-completed-desktop.png"),
        fullPage: true,
      });
    }

    // 5. Open completed batch dashboard directly from the completed row
    await validRow.getByRole("link", { name: "Open dashboard" }).click();
    await expect(page).toHaveURL(/\/dashboard\?batch_id=[0-9a-f-]+/);
    await expect(
      page.getByRole("heading", { name: "Retention Risk Dashboard" })
    ).toBeVisible();

    const kpiRegion = page.getByRole("region", {
      name: "Batch summary metrics",
    });
    await expect(kpiRegion.getByText("25", { exact: true })).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      unexpectedConsoleErrors,
      `Console errors: ${unexpectedConsoleErrors.join("; ")}`
    ).toEqual([]);
    expect(serverErrors, `Server 5xx errors: ${serverErrors.join("; ")}`).toEqual(
      []
    );
  });

  test("displays queued delay notice, failed retry with model mismatch handling, disabled unfinished dashboard, and manager read-only controls", async ({
    page,
    browser,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(page, "analyst@churnbrief.local", analystPassword);

    const queuedId = "11111111-1111-4111-8111-111111111111";
    const failedId = "22222222-2222-4222-8222-222222222222";
    const staleCreatedAt = new Date(Date.now() - 180_000).toISOString();
    const queuedBatch = {
      id: queuedId,
      filename: "delayed-queue.csv",
      status: "queued",
      row_count: 120,
      scored_count: 0,
      error_count: 0,
      model_version_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      model_version: "v1",
      scoring_attempt: 0,
      error_code: null,
      error_message: null,
      created_at: staleCreatedAt,
      started_at: null,
      completed_at: null,
    };

    await page.route(`**/api/v1/batches/${queuedId}`, (route) =>
      route.fulfill({ json: queuedBatch })
    );

    await page.route("**/api/v1/batches?*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            queuedBatch,
            {
              id: failedId,
              filename: "mismatched-model.csv",
              status: "failed",
              row_count: 50,
              scored_count: 10,
              error_count: 0,
              model_version_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
              model_version: "v0",
              scoring_attempt: 2,
              error_code: "MODEL_VERSION_MISMATCH",
              error_message:
                "Batch is pinned to model version v0, but runtime loaded v1",
              created_at: staleCreatedAt,
              started_at: staleCreatedAt,
              completed_at: null,
            },
          ],
          total: 2,
          page: 1,
          page_size: 50,
        }),
      });
    });

    await page.route(`**/api/v1/batches/${failedId}/retry`, async (route) => {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "MODEL_VERSION_MISMATCH",
            message:
              "Batch is pinned to model version v0, but runtime loaded v1",
            details: { pinned_model_version: "v0", loaded_model_version: "v1" },
          },
        }),
      });
    });

    await page.goto("/batches");
    await expect(
      page.getByText("Processing delay detected", { exact: false })
    ).toBeVisible();
    await expect(
      page.getByText("Polling status every 2.5s", { exact: true })
    ).toBeVisible();

    const queuedRow = page
      .locator("tbody tr")
      .filter({ hasText: "delayed-queue.csv" })
      .first();
    await expect(
      queuedRow.getByRole("button", { name: "Open dashboard" })
    ).toBeDisabled();

    const failedRow = page
      .locator("tbody tr")
      .filter({ hasText: "mismatched-model.csv" })
      .first();
    await expect(
      failedRow.getByRole("button", { name: "Open dashboard" })
    ).toBeDisabled();
    await failedRow.getByRole("button", { name: "Retry scoring" }).click();
    await expect(
      page.getByRole("heading", { name: "Pinned model version unavailable" })
    ).toBeVisible();

    // Navigating directly to /dashboard?batch_id=<queued> keeps dashboard blocked
    await page.goto(`/dashboard?batch_id=${queuedId}`);
    await expect(
      page.getByRole("heading", { name: 'Batch "delayed-queue.csv" is queued' })
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Explore customers" })
    ).toBeDisabled();
    await expect(
      page.getByRole("link", { name: "View batch status" })
    ).toHaveAttribute("href", "/batches");

    await page.unroute("**/api/v1/batches?*");
    await page.unroute(`**/api/v1/batches/${queuedId}`);
    await page.unroute(`**/api/v1/batches/${failedId}/retry`);

    // Manager role sees read-only notice and cannot upload or retry
    const managerContext = await browser.newContext({
      viewport: { width: 1440, height: 900 },
    });
    const managerPage = await managerContext.newPage();
    managerPage.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(managerPage, "manager@churnbrief.local", managerPassword);
    await managerPage.goto("/batches");
    await expect(
      managerPage.getByRole("heading", { name: "Batch Upload (Analyst Only)" })
    ).toBeVisible();
    await expect(managerPage.locator("#batch-csv-input")).toHaveCount(0);
    await expect(
      managerPage.getByRole("link", { name: "Download CSV template" })
    ).toBeVisible();
    await expect(
      managerPage.getByRole("button", { name: "Retry scoring" })
    ).toHaveCount(0);

    await managerContext.close();
    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
  });
});
