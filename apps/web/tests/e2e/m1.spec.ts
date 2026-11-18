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

    // 1. Unauthenticated access redirects to /login
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
    await expect(
      page.getByRole("heading", { name: "Sign in to ChurnBrief" })
    ).toBeVisible();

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
    await expect(page).toHaveURL(/\/dashboard/);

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
    await page.getByLabel("Contract").selectOption("Month-to-month");
    await expect(page.getByText(/matching customers/i)).toBeVisible();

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

    // 8. Sign out revokes session and redirects to /login
    isSignedInPhase = false;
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
