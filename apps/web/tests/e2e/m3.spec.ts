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
const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const screenshotDir = process.env.E2E_SCREENSHOT_DIR;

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

test.describe("M3 End-to-End Campaign Lifecycle", () => {
  test("analyst creates and previews campaign, cannot approve (UI + 403 API), manager approves and exports frozen CSV", async ({
    page,
    browser,
  }) => {
    const pageErrors: string[] = [];
    const serverErrors: string[] = [];
    const authenticatedConsoleErrors: string[] = [];
    let isSignedIn = false;

    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (res) => {
      if (res.status() >= 500) {
        serverErrors.push(`${res.status()} ${res.url()}`);
      }
    });
    page.on("console", (msg) => {
      if (msg.type() === "error" && isSignedIn) {
        authenticatedConsoleErrors.push(msg.text());
      }
    });

    await signIn(page, "analyst@churnbrief.local", analystPassword);
    isSignedIn = true;

    // 1. Open Campaigns list and launch New Campaign builder
    await page.getByRole("link", { name: "Campaigns", exact: true }).click();
    await expect(page).toHaveURL(/\/campaigns$/);
    await expect(
      page.getByRole("heading", { name: "Retention Campaigns" })
    ).toBeVisible();
    await expect(
      page.getByText("Assumed, not measured", { exact: false }).first()
    ).toBeVisible();

    const desktopViewport = page.viewportSize();
    await page.setViewportSize({ width: 320, height: 800 });
    await expect(page.getByRole("combobox", { name: "Filter by batch" }).locator("option").nth(1)).toBeAttached();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
    if (desktopViewport) await page.setViewportSize(desktopViewport);

    await page.getByRole("link", { name: "New campaign" }).first().click();
    await expect(page).toHaveURL(/\/campaigns\/new$/);
    await expect(
      page.getByRole("heading", { name: "New Retention Campaign" })
    ).toBeVisible();

    // 2. Fill basics, assumptions, add eligibility rule, capture builder screenshot, save & preview
    const campaignName = `=1+${Date.now()}`;
    await page.getByLabel("Campaign name").fill(campaignName);
    await page.getByLabel("Budget (USD)").fill("1000.00");
    await page.getByLabel("Gross margin (0 to 1)").fill("0.300");
    await page.getByLabel("Horizon (months)").fill("12");
    await page.getByLabel("Min churn probability (0 to 1)").fill("0.000");
    await page.getByLabel("Cost / customer ($)").first().fill("0.01");
    await page.getByLabel(/^Save rate/).first().fill("1.00");

    // Add an eligibility rule on Action #1 (defaults to Contract equals Month-to-month)
    await page.getByRole("button", { name: "+ Add eligibility rule" }).first().click();
    await expect(page.getByLabel("Eligibility field").first()).toHaveValue("Contract");

    if (screenshotDir) {
      fs.mkdirSync(screenshotDir, { recursive: true });
      await page.screenshot({
        path: path.join(screenshotDir, "campaign-builder-desktop.png"),
        fullPage: true,
      });
    }

    await page.getByRole("button", { name: "Save & run preview" }).click();
    await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]+$/);
    const campaignId = page.url().split("/").pop()!;

    // 3. Verify Previewed state, always-visible Assumptions panel, KPIs, by-action & assignments tables
    await expect(
      page.getByRole("heading", { name: campaignName })
    ).toBeVisible();
    await expect(page.getByText("Previewed", { exact: true }).first()).toBeVisible();

    const assumptionsPanel = page.getByRole("region", {
      name: "Campaign assumptions",
    });
    await expect(assumptionsPanel).toBeVisible();
    await expect(
      assumptionsPanel.getByText("Assumed, not measured").first()
    ).toBeVisible();
    await expect(assumptionsPanel.getByText("$1,000.00")).toBeVisible();

    const kpiRegion = page.getByRole("region", {
      name: "Campaign preview metrics",
    });
    await expect(kpiRegion).toBeVisible();
    await expect(kpiRegion.getByText("Targeted customers")).toBeVisible();
    await expect(kpiRegion.getByText("Expected net gain")).toBeVisible();
    await expect(kpiRegion.getByText("Expected saved customers")).toBeVisible();

    await expect(
      page.getByRole("heading", { name: "Allocation by Action" })
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Frozen Customer Assignments" })
    ).toBeVisible();

    // 4. Verify Analyst CANNOT approve (no UI button + 403 FORBIDDEN on direct API call)
    await expect(
      page.getByRole("button", { name: "Approve campaign" })
    ).toHaveCount(0);
    await expect(
      page.getByText(/Only a Manager account can approve/i)
    ).toBeVisible();

    const cookies = await page.context().cookies();
    const csrfCookie = cookies.find((c) => c.name === "churnbrief_csrf")?.value;
    expect(csrfCookie).toBeTruthy();
    const analystApproveRes = await page.request.post(
      `${apiBaseUrl}/api/v1/campaigns/${campaignId}/approve`,
      {
        headers: {
          Origin: new URL(page.url()).origin,
          "X-CSRF-Token": csrfCookie!,
        },
      }
    );
    expect(analystApproveRes.status()).toBe(403);
    const analystApproveJson = await analystApproveRes.json();
    expect(analystApproveJson.error.code).toBe("FORBIDDEN");

    // Capture desktop preview screenshot + mobile overflow check
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "campaign-preview-desktop.png"),
        fullPage: true,
      });
    }

    await page.setViewportSize({ width: 390, height: 844 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "campaign-detail-mobile.png"),
        fullPage: true,
      });
    }
    await page.setViewportSize({ width: 1440, height: 900 });

    // 5. Manager signs in, sees campaign in list, opens detail, approves, and exports frozen CSV
    const managerContext = await browser.newContext({
      viewport: { width: 1440, height: 900 },
    });
    const managerPage = await managerContext.newPage();
    managerPage.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(managerPage, "manager@churnbrief.local", managerPassword);
    await managerPage.goto("/campaigns");
    await expect(managerPage.getByRole("link", { name: campaignName }).first()).toBeVisible();
    await expect(managerPage.getByRole("link", { name: "New campaign" })).toHaveCount(0);

    await managerPage.getByRole("link", { name: campaignName }).first().click();
    await expect(managerPage).toHaveURL(new RegExp(`/campaigns/${campaignId}$`));
    await expect(
      managerPage.getByRole("region", { name: "Campaign assumptions" })
    ).toBeVisible();

    const missingCsrf = await managerPage.request.post(
      `${apiBaseUrl}/api/v1/campaigns/${campaignId}/approve`,
      { headers: { Origin: new URL(managerPage.url()).origin } }
    );
    expect(missingCsrf.status()).toBe(403);
    expect((await missingCsrf.json()).error.code).toBe("CSRF_FAILED");

    await managerPage.getByRole("button", { name: "Approve campaign" }).click();
    await expect(
      managerPage.getByText("Approved Snapshot Locked")
    ).toBeVisible();
    await expect(
      managerPage.getByText("Approved", { exact: true }).first()
    ).toBeVisible();

    const exportLink = managerPage.getByRole("link", {
      name: "Export approved CSV",
    });
    await expect(exportLink).toBeVisible();
    const exportHref = await exportLink.getAttribute("href");
    expect(exportHref).toContain(`/api/v1/campaigns/${campaignId}/export`);

    const [download] = await Promise.all([
      managerPage.waitForEvent("download"),
      exportLink.click(),
    ]);
    expect(download.suggestedFilename()).toBe(`campaign-${campaignId}-approved.csv`);
    const csvText = fs.readFileSync(await download.path(), "utf8");
    expect(csvText).toContain("Assumed, not measured");
    expect(csvText).toContain(`Campaign Name,'${campaignName},Calculated scenario\r\n`);
    expect(csvText).toContain("customer_external_id");
    expect(csvText).toMatch(/^1,[^,]+,/m);

    if (screenshotDir) {
      await managerPage.screenshot({
        path: path.join(screenshotDir, "campaign-approved-desktop.png"),
        fullPage: true,
      });
    }

    await managerContext.close();

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      authenticatedConsoleErrors,
      `Console errors: ${authenticatedConsoleErrors.join("; ")}`
    ).toEqual([]);
    expect(serverErrors, `Server 5xx errors: ${serverErrors.join("; ")}`).toEqual(
      []
    );
  });

  test("explains zero-result preview and surfaces 409 conflict with preview-again prompt", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(page, "analyst@churnbrief.local", analystPassword);
    await page.goto("/campaigns/new");
    await expect(
      page.getByRole("heading", { name: "New Retention Campaign" })
    ).toBeVisible();

    // Zero budget with positive-cost action produces explicit budget explanation
    await page.getByLabel("Campaign name").fill("P12-E2E-Zero Budget");
    await page.getByLabel("Budget (USD)").fill("0.00");
    await page.getByLabel("Min churn probability (0 to 1)").fill("0.000");
    await page.getByLabel("Cost / customer ($)").first().fill("0.01");
    await page.getByLabel(/^Save rate/).first().fill("1.00");
    await page.getByRole("button", { name: "Save & run preview" }).click();
    await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]+$/);
    const zeroCampaignId = page.url().split("/").pop()!;

    const zeroPanel = page.getByRole("status", {
      name: "Zero-result explanation",
    });
    await expect(zeroPanel).toBeVisible();
    await expect(zeroPanel.getByText(/budget/i)).toBeVisible();

    // Simulate a 409 CONFLICT on re-preview -> displays conflict banner with Preview again prompt
    let interceptOnce = true;
    await page.route(`**/api/v1/campaigns/${zeroCampaignId}/preview?*`, async (route) => {
      if (interceptOnce) {
        interceptOnce = false;
        await route.fulfill({
          status: 409,
          contentType: "application/json",
          body: JSON.stringify({
            error: {
              code: "CONFLICT",
              message: "Campaign preview is stale; please preview again",
              details: null,
            },
          }),
        });
        return;
      }
      await route.continue();
    });

    await page.getByRole("button", { name: "Re-run preview" }).click();
    const conflictBanner = page.getByRole("alert", {
      name: "Campaign conflict",
    });
    await expect(conflictBanner).toBeVisible();
    await expect(
      conflictBanner.getByRole("button", { name: "Preview again" })
    ).toBeVisible();

    // Clicking Preview again succeeds against the live backend
    await conflictBanner.getByRole("button", { name: "Preview again" }).click();
    await expect(
      page.getByText(/Preview frozen at revision/i)
    ).toBeVisible();

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
  });

  test("analyst duplicates and edits a campaign independently, compares missing/stale/ready previews, and manager approves from comparison", async ({
    page,
    browser,
  }) => {
    const pageErrors: string[] = [];
    const serverErrors: string[] = [];
    const authenticatedConsoleErrors: string[] = [];
    let isSignedIn = false;

    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (res) => {
      if (res.status() >= 500) {
        serverErrors.push(`${res.status()} ${res.url()}`);
      }
    });
    page.on("console", (msg) => {
      if (msg.type() === "error" && isSignedIn) {
        authenticatedConsoleErrors.push(msg.text());
      }
    });

    const ts = Date.now();
    const planAName = `Compare Plan A ${ts}`;
    const planBName = `Compare Plan B ${ts}`;

    // 1. Analyst signs in and creates + previews Plan A
    await signIn(page, "analyst@churnbrief.local", analystPassword);
    isSignedIn = true;

    await page.goto("/campaigns/new");
    await expect(
      page.getByRole("heading", { name: "New Retention Campaign" })
    ).toBeVisible();
    await page.getByLabel("Campaign name").fill(planAName);
    await page.getByLabel("Budget (USD)").fill("600.00");
    await page.getByLabel("Gross margin (0 to 1)").fill("0.300");
    await page.getByLabel("Horizon (months)").fill("12");
    await page.getByLabel("Min churn probability (0 to 1)").fill("0.200");
    await page.getByLabel("Cost / customer ($)").first().fill("15.00");
    await page.getByLabel(/^Save rate/).first().fill("0.25");
    await page.getByRole("button", { name: "Save & run preview" }).click();
    await expect(page).toHaveURL(/\/campaigns\/[0-9a-f-]+$/);
    const planAId = page.url().split("/").pop()!;

    await expect(page.getByRole("heading", { name: planAName })).toBeVisible();

    // 2. Duplicate Plan A into an independent draft
    await page.getByRole("button", { name: "Duplicate to draft" }).click();
    await expect(page).toHaveURL(
      new RegExp(`/campaigns/[0-9a-f-]+\\?duplicatedFrom=${planAId}$`)
    );
    const planBUrl = new URL(page.url());
    const planBId = planBUrl.pathname.split("/").pop()!;
    expect(planBId).not.toBe(planAId);
    await expect(
      page.getByRole("heading", { name: `${planAName} (Copy)` })
    ).toBeVisible();
    await expect(page.getByText("Draft", { exact: true }).first()).toBeVisible();

    // 3. Compare while copy has no preview -> screen identifies the copy as needing preview
    await page.getByRole("link", { name: "Compare with original" }).first().click();
    await expect(page).toHaveURL(
      new RegExp(`/campaigns/compare\\?left=${planAId}&right=${planBId}$`)
    );
    const blockedAlert = page.getByRole("alert", { name: "Comparison blocked" });
    await expect(blockedAlert).toBeVisible();
    await expect(blockedAlert).toContainText(`${planAName} (Copy)`);
    await expect(page.getByText("Preview missing")).toBeVisible();

    // 4. Open copy, edit independently (save draft without previewing), confirm stale warning
    await page
      .getByRole("article", { name: new RegExp(`Plan B.*${planAName} \\(Copy\\)`) })
      .getByRole("link", { name: "Open campaign" })
      .click();
    await expect(page).toHaveURL(new RegExp(`/campaigns/${planBId}$`));
    await page.getByRole("button", { name: "Edit campaign" }).click();
    await page.getByLabel("Campaign name").fill(planBName);
    await page.getByLabel("Budget (USD)").fill("120.00");
    await page.getByLabel(/^Save rate/).first().fill("0.20");
    await page.getByRole("button", { name: "Save edits", exact: true }).click();
    await expect(page.getByRole("heading", { name: planBName })).toBeVisible();

    // Verify Plan A is unchanged and compare flags Plan B as stale
    await page.goto(`/campaigns/compare?left=${planAId}&right=${planBId}`);
    await expect(page.getByRole("alert", { name: "Comparison blocked" })).toContainText(
      planBName
    );
    await expect(page.getByText("Preview stale")).toBeVisible();

    // 5. Analyst triggers preview directly from comparison view -> unlocks side-by-side results
    await page.getByRole("button", { name: "Run preview" }).click();
    const outcomesSection = page.getByRole("region", {
      name: "Scenario comparison metrics",
    });
    await expect(outcomesSection).toBeVisible();
    await expect(outcomesSection.getByText("Total spend")).toBeVisible();
    await expect(outcomesSection.getByText("Customers reached")).toBeVisible();
    await expect(outcomesSection.getByText("Expected net gain")).toBeVisible();
    await expect(
      outcomesSection.getByText("Calculated scenario").first()
    ).toBeVisible();

    const actionsSection = page.getByRole("region", {
      name: "Action comparison",
      exact: true,
    });
    await expect(actionsSection).toBeVisible();
    await expect(
      actionsSection.getByText("Assumed, not measured").first()
    ).toBeVisible();
    await expect(
      actionsSection.getByText("Calculated scenario").first()
    ).toBeVisible();
    await expect(actionsSection.getByText("Assumptions differ")).toBeVisible();

    // Responsive check on desktop and mobile (zero horizontal page overflow)
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    await page.setViewportSize({ width: 390, height: 844 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
    await page.setViewportSize({ width: 1440, height: 900 });

    // 6. Manager selects both campaigns from list, reviews comparison, opens Plan B, and approves
    const managerContext = await browser.newContext({
      viewport: { width: 1440, height: 900 },
    });
    const managerPage = await managerContext.newPage();
    managerPage.on("pageerror", (err) => pageErrors.push(err.message));

    await signIn(managerPage, "manager@churnbrief.local", managerPassword);
    await managerPage.goto("/campaigns");
    await expect(managerPage.getByRole("button", { name: "Duplicate" })).toHaveCount(0);
    await managerPage
      .getByLabel(`Select ${planAName} for comparison`)
      .check();
    await managerPage
      .getByLabel(`Select ${planBName} for comparison`)
      .check();
    await managerPage
      .getByRole("link", { name: "Compare selected campaigns" })
      .click();
    await expect(managerPage).toHaveURL(
      new RegExp(`/campaigns/compare\\?left=${planAId}&right=${planBId}$`)
    );
    await expect(
      managerPage.getByRole("region", { name: "Scenario comparison metrics" })
    ).toBeVisible();

    await managerPage
      .getByRole("article", { name: new RegExp(`Plan B.*${planBName}`) })
      .getByRole("link", { name: "Open to approve" })
      .click();
    await expect(managerPage).toHaveURL(new RegExp(`/campaigns/${planBId}$`));
    await managerPage.getByRole("button", { name: "Approve campaign" }).click();
    await expect(
      managerPage.getByText("Approved Snapshot Locked")
    ).toBeVisible();

    await managerContext.close();

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      authenticatedConsoleErrors,
      `Console errors: ${authenticatedConsoleErrors.join("; ")}`
    ).toEqual([]);
    expect(serverErrors, `Server 5xx errors: ${serverErrors.join("; ")}`).toEqual(
      []
    );
  });
});
