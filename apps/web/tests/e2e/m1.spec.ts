import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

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
const screenshotDir = process.env.E2E_SCREENSHOT_DIR;

test("public home explains the demo and leads to the protected dashboard", async ({ page }) => {
  let apiRequests = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/v1/")) {
      apiRequests++;
    }
  });

  await page.goto("/");
  const heading = page.getByRole("heading", { name: "See which customers might leave." });
  await expect(heading).toBeVisible();
  await expect(heading).toHaveCSS("font-weight", "700");
  await expect(page.getByText("7,043", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  await page.getByRole("link", { name: "How it works" }).click();
  await expect(page).toHaveURL(/\/#how-it-works$/);
  await expect(page.getByRole("heading", { name: "How it works" })).toBeVisible();
  expect(apiRequests).toBe(0);
  await page.evaluate(() => window.scrollTo(0, 0));

  for (const width of [320, 390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (screenshotDir && (width === 390 || width === 1440)) {
      fs.mkdirSync(screenshotDir, { recursive: true });
      await page.screenshot({
        path: path.join(screenshotDir, width === 390 ? "home-mobile.png" : "home-desktop.png"),
        fullPage: true,
      });
    }
  }

  await page.getByRole("link", { name: "Open demo dashboard" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to ChurnBrief" })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("next")).toBe("/dashboard");
  await page.getByRole("link", { name: "ChurnBrief home" }).click();
  await expect(page.getByRole("heading", { name: "See which customers might leave." })).toBeVisible();
});

test.describe("M1 End-to-End Flow", () => {
  test("login, dashboard, customer explorer, SHAP profile, model card, responsive layout, and logout", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    const authenticatedConsoleErrors: string[] = [];
    const serverErrors: string[] = [];
    let isSignedInPhase = false;

    page.on("console", (msg) => {
      if (msg.type() === "error" && isSignedInPhase) {
        authenticatedConsoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      pageErrors.push(err.message);
    });
    page.on("response", (response) => {
      if (response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });

    // 1. A network error keeps the destination, and a 401 redirects to sign-in.
    await page.route("**/api/v1/auth/me", (route) => route.abort());
    await page.goto("/dashboard?view=summary");
    await expect(page.getByRole("heading", { name: "Workspace unavailable" })).toBeVisible();
    await expect(page).toHaveURL(/\/dashboard\?view=summary/);
    await page.unroute("**/api/v1/auth/me");
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(
      page.getByRole("heading", { name: "Sign in to ChurnBrief" })
    ).toBeVisible();
    expect(new URL(page.url()).searchParams.get("next")).toBe("/dashboard?view=summary");

    if (screenshotDir) {
      fs.mkdirSync(screenshotDir, { recursive: true });
      await page.screenshot({ path: path.join(screenshotDir, "login-desktop.png") });
    }

    // 2. Wrong password returns crisp API error envelope message
    await page.getByLabel("Email").fill("analyst@churnbrief.local");
    await page.getByLabel("Password").fill("incorrect-password-check");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(
      page.getByText(/invalid email or password/i)
    ).toBeVisible();

    // 3. Valid analyst login lands on /dashboard with 7,043 Telco metrics
    isSignedInPhase = true;
    await page.getByLabel("Password").fill(analystPassword);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard\?view=summary/);

    await expect(
      page.getByRole("heading", { name: "Retention Risk Dashboard" })
    ).toBeVisible();
    const kpiRegion = page.getByRole("region", {
      name: "Batch summary metrics",
    });
    await expect(kpiRegion.getByText("7,043")).toBeVisible();
    await expect(kpiRegion.getByText("26.6%")).toBeVisible();
    await expect(kpiRegion.getByText("1,506")).toBeVisible();
    await expect(kpiRegion.getByText("$1,679,808")).toBeVisible();
    await expect(
      page.getByText("Annualized revenue exposure", { exact: false }).first()
    ).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();

    const demoBatchId = await page.getByLabel("Batch", { exact: true }).inputValue();
    const recentBatchesRoute = (url: URL) =>
      url.pathname === "/api/v1/batches" && url.searchParams.get("page_size") === "50";
    await page.route(recentBatchesRoute, async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      await route.fulfill({
        response,
        json: { ...body, total: 51, items: body.items.filter((batch: { id: string }) => batch.id !== demoBatchId) },
      });
    });
    await page.goto(`/dashboard?batch_id=${demoBatchId}`);
    await expect(page.getByLabel("Batch", { exact: true })).toHaveValue(demoBatchId);
    await expect(kpiRegion.getByText("7,043")).toBeVisible();
    await page.goto(`/customers?batch_id=${demoBatchId}`);
    await expect(page.getByLabel("Batch", { exact: true })).toHaveValue(demoBatchId);
    await expect(page.getByText(/matching customers/i)).toBeVisible();
    await page.unroute(recentBatchesRoute);
    await page.goto("/dashboard?view=summary");
    await expect(kpiRegion.getByText("7,043")).toBeVisible();

    if (screenshotDir) {
      fs.mkdirSync(screenshotDir, { recursive: true });
      await page.screenshot({
        path: path.join(screenshotDir, "dashboard-desktop.png"),
        fullPage: true,
      });
    }

    // 4. Customer Explorer filters & navigation to detail profile
    await page.getByRole("link", { name: "Customers", exact: true }).click();
    await expect(page).toHaveURL(/\/customers/);
    await expect(
      page.getByRole("heading", { name: "Customer Risk Explorer" })
    ).toBeVisible();

    await page.getByLabel("Risk Tier").selectOption("high");
    await expect(page).toHaveURL(/tier=high/);
    await page.getByLabel("Contract").selectOption("Month-to-month");
    await expect(page).toHaveURL(/contract=Month-to-month/);
    await expect(page).toHaveURL(/tier=high/);
    await expect(page.getByText(/matching customers/i)).toBeVisible();
    await expect(page.getByRole("row").nth(1).getByText("High", { exact: true })).toBeVisible();

    if (screenshotDir) {
      await page.screenshot({ path: path.join(screenshotDir, "customers-desktop.png") });
    }

    const firstCustomerLink = page.locator("tbody tr td a").first();
    const customerExternalId = (await firstCustomerLink.innerText()).trim();
    await firstCustomerLink.click();

    // 5. Customer Profile: probability, full 22-feature SHAP log-odds chart, cross-batch label
    await expect(page).toHaveURL(/\/customers\/[0-9a-f-]+/);
    await expect(
      page.getByRole("heading", { name: `Customer ${customerExternalId}` })
    ).toBeVisible();
    await expect(
      page.getByText("Exact SHAP Log-Odds Breakdown (22 features)")
    ).toBeVisible();
    await expect(
      page.getByText(/Pushes risk (up|down)/).first()
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Appearances across uploaded batches" })
    ).toBeVisible();

    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "customer-desktop.png"),
        fullPage: true,
      });
    }

    // 6. Model Card page
    await page.getByRole("link", { name: "Model Info", exact: true }).click();
    await expect(page).toHaveURL(/\/model/);
    await expect(
      page.getByRole("heading", { name: "Model Card & Evaluation" })
    ).toBeVisible();
    await expect(page.getByText("0.8464").first()).toBeVisible();
    await expect(
      page.getByText(/Data Snapshot & Generalization Limitations/)
    ).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();

    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "model-desktop.png"),
        fullPage: true,
      });
    }

    // 7. Mobile viewport overflow & menu navigation check
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/dashboard");
    await expect(page.getByText("7,043").first()).toBeVisible();
    const dashboardOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(dashboardOverflow).toBe(false);

    if (screenshotDir) {
      await page.screenshot({
        path: path.join(screenshotDir, "dashboard-mobile.png"),
        fullPage: true,
      });
    }

    await page
      .getByRole("button", { name: "Open navigation menu" })
      .click();
    await page
      .getByRole("navigation", { name: "Mobile navigation" })
      .getByRole("link", { name: "Customers" })
      .click();
    await expect(page).toHaveURL(/\/customers/);
    await expect(page.getByText(/matching customers/i)).toBeVisible();
    const customersOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(customersOverflow).toBe(false);

    for (const width of [320, 768]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }

    // 8. Sign out revokes session and redirects to /login
    isSignedInPhase = false;
    await page.route("**/api/v1/auth/logout", (route) => route.abort());
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Could not sign out" })).toBeVisible();
    await expect(page).toHaveURL(/\/customers/);
    await page.unroute("**/api/v1/auth/logout");
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);

    expect(pageErrors, `Page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      authenticatedConsoleErrors,
      `Authenticated console errors: ${authenticatedConsoleErrors.join("; ")}`
    ).toEqual([]);
    expect(serverErrors, `Server 5xx errors: ${serverErrors.join("; ")}`).toEqual(
      []
    );
  });
});
