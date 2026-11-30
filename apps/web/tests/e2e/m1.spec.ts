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
const managerPassword =
  readRepoEnvValue("DEMO_MANAGER_PASSWORD") ?? "change-me-manager-password";
const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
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
  await expect(heading).toHaveCSS("font-family", /Instrument Serif/);
  const brandMark = page.getByRole("link", { name: "ChurnBrief home" }).locator("img");
  await expect.poll(() => brandMark.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  const faviconUrl = await page.locator('link[rel="icon"]').evaluate((el) => (el as HTMLLinkElement).href);
  const faviconResponse = await page.request.get(faviconUrl);
  expect(faviconResponse.ok()).toBe(true);
  expect(await faviconResponse.body()).toEqual(fs.readFileSync(path.resolve(__dirname, "../../src/app/favicon.ico")));
  await expect(page.getByText("7,043", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  await page.getByRole("link", { name: "How it works" }).click();
  await expect(page).toHaveURL(/\/#how-it-works$/);
  await expect(page.getByRole("heading", { name: "How it works" })).toBeVisible();
  await page.getByText("What does the demo show?", { exact: true }).click();
  await expect(page.getByText(/7,043 customers in one snapshot/)).toBeVisible();
  expect(apiRequests).toBe(0);
  await page.evaluate(() => window.scrollTo(0, 0));

  for (const width of [320, 390, 672, 673, 768, 1440]) {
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

test("documentation is public and explains the workspace from the homepage", async ({ page }) => {
  const apiRequests: string[] = [];
  page.on("request", (request) => {
    const pathname = new URL(request.url()).pathname;
    if (pathname.startsWith("/api/v1/")) apiRequests.push(pathname);
  });

  await page.emulateMedia({ colorScheme: "dark" });
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/");
  const mainNav = page.getByRole("navigation", { name: "Main navigation" });
  const openMenu = mainNav.getByRole("button", { name: "Open navigation menu" });
  const documentationLink = mainNav.getByRole("link", { name: "Documentation", exact: true });
  await expect(documentationLink).toBeHidden();
  await expect(page.getByRole("main").getByRole("link", { name: "Documentation", exact: true })).toHaveCount(0);
  await openMenu.press("Enter");
  await expect(mainNav.getByRole("button", { name: "Close navigation menu" })).toHaveAttribute("aria-expanded", "true");
  const howItWorks = mainNav.getByRole("link", { name: "How it works", exact: true });
  await expect(howItWorks).toBeFocused();
  await expect(mainNav.getByRole("link", { name: "Sign in", exact: true })).toHaveAttribute("href", "/login");
  await howItWorks.press("Escape");
  await expect(openMenu).toBeFocused();
  await expect(documentationLink).toBeHidden();
  await openMenu.click();
  await howItWorks.click();
  await expect(page).toHaveURL(/\/#how-it-works$/);
  await expect(openMenu).toHaveAttribute("aria-expanded", "false");
  await openMenu.click();
  await documentationLink.click();
  await expect(page).toHaveURL(/\/documentation$/);
  await expect(page.getByRole("heading", { name: "Documentation", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Dark mode" })).toHaveAttribute("aria-pressed", "true");
  await expect(openMenu).toHaveAttribute("aria-expanded", "false");
  await openMenu.click();
  const headerFeedback = mainNav.getByRole("link", { name: "Feedback", exact: true });
  await expect(headerFeedback).toHaveAttribute("href", "/#feedback");
  await headerFeedback.press("Escape");
  await expect(openMenu).toBeFocused();

  const contents = page.getByRole("navigation", { name: "On this page" });
  const contentsToggle = contents.getByRole("button", { name: "On this page" });
  const startHere = contents.getByRole("link", { name: "Start here", exact: true });
  await expect(startHere).toBeHidden();
  await contentsToggle.press("Enter");
  await page.keyboard.press("Tab");
  await expect(startHere).toBeFocused();
  await startHere.press("Escape");
  await expect(contentsToggle).toBeFocused();
  await expect(startHere).toBeHidden();
  await contentsToggle.click();
  for (const topic of ["Start here", "Batches", "Dashboard", "Customers", "Segments", "Campaigns", "Pilot outcomes", "Model Info", "Feedback"]) {
    await expect(contents.getByRole("link", { name: topic, exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: topic, exact: true })).toBeVisible();
  }

  await contents.getByRole("link", { name: "Campaigns", exact: true }).click();
  await expect(page).toHaveURL(/\/documentation#campaigns$/);
  await expect(contentsToggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("heading", { name: "Campaigns", exact: true })).toBeInViewport();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Compare two plans" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(contentsToggle).toBeHidden();
  await expect(startHere).toBeVisible();
  await page.getByRole("button", { name: "Dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  await page.getByRole("link", { name: "Send homepage feedback" }).click();
  await expect(page).toHaveURL(/\/#feedback$/);
  await expect(page.getByRole("heading", { name: "Send us feedback" })).toBeVisible();
  expect(apiRequests).toEqual([]);
});

test("visitors send feedback from home and only managers can read the inbox", async ({ page, browser }) => {
  const feedbackUrl = `${apiBaseUrl}/api/v1/feedback`;
  const message = `Feedback check ${Date.now()}\nPlease add more example batches.`;
  await page.goto("/");
  const headers = { Origin: new URL(page.url()).origin };
  expect((await page.request.get(feedbackUrl)).status()).toBe(401);
  expect((await page.request.post(feedbackUrl, { data: { message } })).status()).toBe(403);
  expect((await page.request.post(feedbackUrl, { headers, data: { message: " ".repeat(40) } })).status()).toBe(422);
  expect((await page.request.post(feedbackUrl, { headers, data: { message: "x".repeat(33_000) } })).status()).toBe(413);

  await page.getByRole("link", { name: "Feedback", exact: true }).click();
  await expect(page).toHaveURL(/\/#feedback$/);
  const form = page.getByRole("region", { name: "Send us feedback" });
  const input = form.getByLabel("Your feedback");
  const send = form.getByRole("button", { name: "Send feedback" });
  await expect(send).toBeDisabled();
  await input.fill(message);
  await send.click();
  await expect(form.getByRole("status")).toContainText("Your feedback was sent");
  await expect(input).toBeEmpty();

  await page.goto("/login?next=/feedback");
  await page.getByLabel("Email").fill("manager@churnbrief.local");
  await page.getByLabel("Password", { exact: true }).fill(managerPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Feedback inbox" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Visitor feedback" })).toContainText(message);
  const inboxResponse = await page.request.get(feedbackUrl);
  expect(inboxResponse.headers()["cache-control"]).toBe("no-store");

  const analystContext = await browser.newContext();
  try {
    const analystPage = await analystContext.newPage();
    await analystPage.goto(new URL("/login?next=/feedback", page.url()).href);
    await analystPage.getByLabel("Email").fill("analyst@churnbrief.local");
    await analystPage.getByLabel("Password", { exact: true }).fill(analystPassword);
    await analystPage.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(analystPage.getByRole("heading", { name: "Manager access required" })).toBeVisible();
    expect((await analystPage.request.get(feedbackUrl)).status()).toBe(403);
  } finally {
    await analystContext.close();
  }

  for (let attempt = 1; attempt <= 5; attempt++) {
    const response = await page.request.post(feedbackUrl, { headers, data: { message: `Rate limit check ${attempt}` } });
    expect(response.status()).toBe(attempt === 5 ? 429 : 204);
  }
});

test("theme follows the device on first visit and keeps a manual change across routes", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const themeToggle = page.getByRole("button", { name: "Dark mode" });
  const root = page.locator("html");
  await expect(themeToggle).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(17, 26, 44)");

  await themeToggle.focus();
  await themeToggle.press("Space");
  await expect(themeToggle).toHaveAttribute("aria-pressed", "false");
  await expect(root).toHaveAttribute("data-theme", "light");

  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Sign in to ChurnBrief" })).toBeVisible();
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "light");
  await expect(themeToggle).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(243, 245, 250)");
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
    const passwordInput = page.getByLabel("Password", { exact: true });
    await passwordInput.fill("incorrect-password-check");
    await expect(passwordInput).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Show password" }).press("Space");
    await expect(passwordInput).toHaveAttribute("type", "text");
    await expect(passwordInput).toHaveValue("incorrect-password-check");
    await page.getByRole("button", { name: "Hide password" }).click();
    await expect(passwordInput).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(
      page.getByText(/invalid email or password/i)
    ).toBeVisible();

    // 3. Valid analyst login lands on /dashboard with 7,043 Telco metrics
    isSignedInPhase = true;
    await passwordInput.fill(analystPassword);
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
    await expect(kpiRegion.getByText(/^v\d+$/i)).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Help / Docs" })).toHaveAttribute("href", "/documentation");
    await expect(page.locator("header").getByText(/^Model .+ ready$/i)).toHaveCount(0);
    await expect(
      page.getByText("Annualized revenue exposure", { exact: false }).first()
    ).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();
    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await expect(page.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute("aria-expanded", "false");
    await expect(page.getByRole("navigation", { name: "Primary navigation" }).getByRole("link", { name: "Customers" })).toBeVisible();
    await page.getByRole("button", { name: "Dark mode" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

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
    await page.getByRole("button", { name: "Expand sidebar" }).click();
    await expect(page.getByRole("button", { name: "Collapse sidebar" })).toHaveAttribute("aria-expanded", "true");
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
    await expect(page.getByRole("button", { name: "Dark mode" })).toHaveAttribute("aria-pressed", "true");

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

    const shapChart = page.locator("section").filter({
      has: page.getByRole("heading", { name: "Full 22-Feature Explanation (Predicted)" }),
    });
    const shapBar = shapChart.locator(".recharts-bar-rectangle path").first();
    const tooltip = shapChart.locator(".recharts-default-tooltip");
    const themeToggle = page.getByRole("button", { name: "Dark mode" });
    for (const darkMode of [true, false]) {
      await expect(themeToggle).toHaveAttribute("aria-pressed", String(darkMode));
      await shapBar.hover();
      await expect(tooltip).toBeVisible();
      const value = tooltip.locator(".recharts-tooltip-item-value");
      await expect(value).toContainText("log-odds contribution");
      await expect(value).toHaveCSS("color", await tooltip.evaluate((el) => getComputedStyle(el).color));
      await expect(shapChart.locator(".recharts-tooltip-cursor")).toHaveAttribute("fill", "var(--bg-hover)");
      await themeToggle.click();
    }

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
