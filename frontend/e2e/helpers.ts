/** Shared steps for the GUI tests. The demo account is the local test account from samples/demo/README.md. */
import { expect, type Page } from "@playwright/test";

export const DEMO_EMAIL = process.env.HMAP_DEMO_EMAIL ?? "mid-eval@example.test";
export const DEMO_PASSWORD = process.env.HMAP_DEMO_PASSWORD ?? "Hmap-demo-2026";

export async function signIn(page: Page, email = DEMO_EMAIL, password = DEMO_PASSWORD): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /^Good (morning|afternoon|evening)/ })).toBeVisible();
}

/** Opens one tab of the project history ("Requirements", "Plan", "Review"...) and scrolls to it. */
export async function openProjectTab(page: Page, name: string): Promise<void> {
  const tab = page.getByRole("tablist", { name: "Project history" }).getByRole("tab", { name, exact: true });
  await tab.click();
  await tab.scrollIntoViewIfNeeded();
}

export const unique = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
