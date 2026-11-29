/** Signs the demo account in once and saves the session, so the other GUI tests do not each log in (the platform
 * allows 10 sign-ins per account per 5 minutes: brute-force protection, ST-13). */
import { test as setup } from "@playwright/test";

import { signIn } from "./helpers";

const SESSION = "test-results/.auth/demo.json";

setup("sign in the demo account", async ({ page }) => {
  await signIn(page);
  await page.context().storageState({ path: SESSION });
});
