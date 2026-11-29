/** GUI-13: the dashboard on a phone-sized screen (Pixel 7 project) and on desktop. @responsive */
import { expect, test } from "@playwright/test";



test("GUI-13 workspace and project page fit the screen @responsive", async ({ page }) => {
  await page.goto("/");                         // signed in by e2e/auth.setup.ts
  await expect(page.getByRole("button", { name: "Create project" })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);                       // no sideways scrolling
  await page.screenshot({ path: `test-results/GUI-13-workspace-${test.info().project.name}.png`, fullPage: true });

  await page.getByRole("region", { name: "Projects" }).getByRole("link").first().click();
  await expect(page.getByRole("tablist", { name: "Project history" })).toBeVisible();
  const overflow2 = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow2).toBeLessThanOrEqual(1);
  await page.screenshot({ path: `test-results/GUI-13-project-${test.info().project.name}.png` });
});
