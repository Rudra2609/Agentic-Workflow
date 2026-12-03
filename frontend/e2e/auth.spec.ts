/** GUI-01 … GUI-03, GUI-12: signing up, signing in and out (docs/testing/gui-testing.md). */
import { expect, test } from "@playwright/test";

import { DEMO_EMAIL, signIn, unique } from "./helpers";

test.describe("accounts", () => {
  test("GUI-01 sign in: empty fields, wrong password, then success", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Enter the email address you signed up with.")).toBeVisible();
    await expect(page.getByText("Enter your password.")).toBeVisible();

    await page.getByLabel("Email address").fill(DEMO_EMAIL);
    await page.getByLabel("Password", { exact: true }).fill("wrong-password-123");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Email or password is incorrect.")).toBeVisible();

    await signIn(page);
    await expect(page.getByText("What would you like your AI team to do?")).toBeVisible();
  });

  test("GUI-02 sign up: weak passwords are explained, a good one creates an empty workspace", async ({ page }) => {
    const id = unique();
    await page.goto("/register");
    await page.getByLabel("Name").fill("Playwright Tester");
    await page.getByLabel("Email address").fill(`pw-${id}@example.test`);
    await page.getByLabel("Password", { exact: true }).fill("short");
    await page.getByLabel("Confirm password").fill("different");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Use at least 10 characters.")).toBeVisible();
    await expect(page.getByText("Password requirements")).toBeVisible();   // live checklist under the field
    await expect(page.getByText("The passwords don't match.")).toBeVisible();

    await page.getByLabel("Password", { exact: true }).fill(`Pw-${id}-lantern-1`);
    await page.getByLabel("Confirm password").fill(`Pw-${id}-lantern-1`);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Don't include your name or email address in the password.")).toBeVisible();

    await page.getByLabel("Password", { exact: true }).fill("Quiet-harbor-lantern-58");
    await page.getByLabel("Confirm password").fill("Quiet-harbor-lantern-58");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: /Good (morning|afternoon|evening), Playwright/ })).toBeVisible();
    await expect(page.getByText("Your workspace is ready.")).toBeVisible();   // another user's projects are not shown
  });

  test("GUI-12 sign out ends the session and protects project pages", async ({ page }) => {
    await signIn(page);
    await page.getByRole("button", { name: /Account menu/ }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });
});
