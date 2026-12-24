import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("register, sign in, ingest, investigate, resolve and isolate a project", async ({
  page,
  browser,
}) => {
  const email = `workflow-${randomUUID()}@example.test`;
  const password = "browser test passphrase";
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Workflow Analyst");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await page.locator(".account-menu summary").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to LogLens" }),
  ).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await page.getByLabel("Project name").fill("Checkout workflow");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  const project = new URL(page.url()).pathname;
  await page.getByRole("link", { name: "Ingest logs" }).click();
  const sample = {
    timestamp: new Date(Date.now() - 1000).toISOString(),
    severity: "ERROR",
    message: "Payment gateway timed out",
    service: "checkout",
    exception_type: "PaymentTimeout",
  };
  await page.getByLabel("Log file").setInputFiles({
    name: "sample.jsonl",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(sample) + "\n"),
  });
  await page.getByRole("button", { name: "Upload logs" }).click();
  await expect(page.getByRole("status")).toContainText("1 accepted");
  await page.getByRole("link", { name: "Open Log Explorer" }).click();
  await page.getByRole("textbox", { name: "Search logs" }).fill("gateway");
  await expect(page).toHaveURL(/q=gateway/);
  await page.getByText("Payment gateway timed out", { exact: true }).click();
  await page.getByRole("link", { name: "Inspect log" }).click();
  await expect(page.getByRole("heading", { name: "Log detail" })).toBeVisible();
  await page.getByRole("button", { name: "Raw" }).click();
  await expect(page.locator("pre")).toContainText("Payment gateway timed out");
  await page.getByRole("link", { name: "Error group", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "PaymentTimeout" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Create incident" }).click();
  await page.getByLabel("Title").fill("Investigate checkout");
  await page
    .getByRole("button", { name: "Create incident", exact: true })
    .click();
  await page.getByRole("button", { name: "Start investigating" }).click();
  await expect(
    page.locator(".heading").getByText("Investigating", { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Resolution notes")
    .fill("Restored upstream connectivity.");
  await page.getByRole("button", { name: "Resolve incident" }).click();
  await expect(
    page.locator(".heading").getByText("Resolved", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Restored upstream connectivity.", { exact: true }),
  ).toBeVisible();

  const stranger = await browser.newPage();
  await stranger.goto(new URL("/register", page.url()).href);
  await stranger.getByLabel("Name", { exact: true }).fill("Other Analyst");
  await stranger
    .getByLabel("Email")
    .fill(`stranger-${randomUUID()}@example.test`);
  await stranger.getByLabel("Password").fill(password);
  await stranger.getByRole("button", { name: "Create account" }).click();
  await expect(
    stranger.getByRole("heading", { name: "Projects" }),
  ).toBeVisible();
  await stranger.goto(new URL(project + "/logs", page.url()).href);
  await expect(stranger.getByText("Project unavailable")).toBeVisible();
  await stranger.close();
});

test("mobile navigation and theme switching", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Mobile Analyst");
  await page.getByLabel("Email").fill(`mobile-${randomUUID()}@example.test`);
  await page.getByLabel("Password").fill("browser test passphrase");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Project name").fill("Mobile project");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("link", { name: "Log Explorer" }).click();
  await expect(
    page.getByRole("heading", { name: "Log Explorer" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Toggle navigation" }),
  ).toHaveAttribute("aria-expanded", "false");
  await page.getByRole("button", { name: "Light theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});
