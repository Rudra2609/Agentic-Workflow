/**
 * Automated GUI tests (docs/testing/gui-testing.md). They drive a real Chromium browser against the running
 * dashboard, so start the platform first:
 *
 *   make demo-replay          # recorded model answers: no model, key or network needed
 *   cd frontend && npm run test:e2e
 *
 * HMAP_E2E_URL changes the address (default http://127.0.0.1:3000). Screenshots of every test land in
 * test-results/; the HTML report in playwright-report/.
 */
import { defineConfig, devices } from "@playwright/test";

const SESSION = "test-results/.auth/demo.json";

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.HMAP_E2E_URL ?? "http://127.0.0.1:3000",
    screenshot: "on",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /auth\.setup\.ts/ },
    // account tests sign in themselves; everything else reuses the session saved by the setup step
    { name: "accounts", testMatch: /auth\.spec\.ts/, use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 860 } } },
    {
      name: "desktop",
      testIgnore: /auth\.(spec|setup)\.ts/,
      dependencies: ["setup"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 860 }, storageState: SESSION },
    },
    {
      name: "phone",
      grep: /@responsive/,
      dependencies: ["setup"],
      use: { ...devices["Pixel 7"], storageState: SESSION },
    },
  ],
});
