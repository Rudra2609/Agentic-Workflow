/** GUI-04 … GUI-11: a project from goal to final review, upload, Stop (docs/testing/gui-testing.md). Replay mode. */
import path from "node:path";

import { expect, test } from "@playwright/test";

import { openProjectTab, unique } from "./helpers";

const SAMPLES = path.resolve(process.cwd(), "../samples/demo");   // run from frontend/

test.describe("projects", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");                       // signed in by e2e/auth.setup.ts
  });

  test("GUI-04/07/08 goal -> plan waits for approval -> approve -> completed", async ({ page }) => {
    test.setTimeout(180_000);
    const name = `GUI goal ${unique()}`;
    await page.getByLabel("Your goal").fill("Write a multi-client TCP chat server in Python with tests and a short README.");
    await page.getByLabel("Review the plan first").check();
    await page.getByLabel("Project name (optional)").fill(name);
    await page.getByRole("button", { name: "Create project" }).click();

    await expect(page.getByRole("heading", { name })).toBeVisible();
    await expect(page.getByText("Your plan is ready. Review it before work continues.").first()).toBeVisible({ timeout: 60_000 });
    await page.screenshot({ path: "test-results/GUI-04-plan-waiting-for-approval.png", fullPage: false });

    await openProjectTab(page, "Plan");
    const graph = page.getByTestId("plan-graph");
    await expect(graph.locator(".react-flow__node").first()).toBeVisible();
    await graph.screenshot({ path: "test-results/GUI-07-plan-graph.png" });

    await page.getByLabel("Note (optional)").fill("Approved by the GUI test.");
    await page.getByRole("button", { name: "Approve and start" }).click();
    await expect(page.getByText("All steps finished successfully.")).toBeVisible({ timeout: 150_000 });
    await page.screenshot({ path: "test-results/GUI-08-completed.png" });

    await openProjectTab(page, "Review");
    await expect(page.getByRole("heading", { name: "Final review" })).toBeVisible();
    await expect(page.getByText(/Round 0/).first()).toBeVisible();
    await page.screenshot({ path: "test-results/GUI-11-review.png" });

    await openProjectTab(page, "Testing");
    await expect(page.getByText(/tests passed/).first()).toBeVisible();
    await page.screenshot({ path: "test-results/GUI-10-testing.png" });
    await expect(page.getByRole("link", { name: "Download submission" })).toBeVisible();
  });

  test("GUI-05/06 upload a PDF brief: requirements, constraints and marks are extracted", async ({ page }) => {
    test.setTimeout(180_000);
    await page.getByRole("tab", { name: "Upload a document" }).click();
    await page.getByLabel("Choose files").setInputFiles(path.join(SAMPLES, "tcp_chat_assignment.pdf"));
    await expect(page.getByText("tcp_chat_assignment.pdf").first()).toBeVisible();
    await page.getByLabel("Review the plan first").check();
    await page.getByRole("button", { name: "Create project" }).click();

    await expect(page.getByText("Your plan is ready. Review it before work continues.").first()).toBeVisible({ timeout: 90_000 });
    await openProjectTab(page, "Requirements");
    await expect(page.getByText("The server must accept at least 10 clients connected at the same time.")).toBeVisible();
    await expect(page.getByText(/8 requirements · 4 constraints · 3 deliverables · 6 marking criteria · 100 marks/)).toBeVisible();
    await page.screenshot({ path: "test-results/GUI-06-requirements.png" });
  });

  test("GUI-07b the plan graph draws when the page opens straight on the Plan tab", async ({ page }) => {
    // regression check for the possible defect seen during the manual run (graph blank in a background tab)
    await page.getByLabel("Your goal").fill("Write a multi-client TCP chat server in Python with tests and a short README.");
    await page.getByLabel("Review the plan first").check();
    await page.getByRole("button", { name: "Create project" }).click();
    await expect(page.getByText("Your plan is ready. Review it before work continues.").first()).toBeVisible({ timeout: 60_000 });
    const url = new URL(page.url());
    await page.goto(`${url.pathname}?tab=plan`);                    // a fresh page load, straight on the Plan tab
    const graph = page.getByTestId("plan-graph");
    await expect(graph.locator(".react-flow__node").first()).toBeVisible();
    await expect(graph.locator(".react-flow__edge").first()).toBeAttached();
  });

  test("GUI-09 Stop asks for confirmation and stops the project", async ({ page }) => {
    await page.getByLabel("Your goal").fill("Research five note-taking apps and compare their prices.");
    await page.getByLabel("Review the plan first").check();
    await page.getByRole("button", { name: "Create project" }).click();
    await expect(page.getByText("Your plan is ready. Review it before work continues.").first()).toBeVisible({ timeout: 60_000 });

    await page.getByRole("button", { name: "Stop project" }).click();
    await expect(page.getByText("Stop all work on this project?")).toBeVisible();
    await page.screenshot({ path: "test-results/GUI-09-stop-confirm.png" });
    await page.getByRole("button", { name: "Yes, stop now" }).click();
    await expect(page.getByText("Stopped: stopped by user.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Run again" })).toBeVisible();
  });
});
