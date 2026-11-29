import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    // Pure-logic tests run in Node; component/hook tests opt in with `// @vitest-environment happy-dom`.
    environment: "node",
    // members keep their panel tests next to the panel (src/features/<plugin>/*.test.ts)
    include: ["tests/**/*.test.{ts,tsx}", "src/features/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    // `npm run test:coverage`: logic modules (pages and panels are covered by the GUI tests in e2e/)
    coverage: {
      provider: "v8",
      reporter: ["text", "html", "json-summary"],
      reportsDirectory: "coverage",
      include: ["src/lib/**/*.{ts,tsx}", "src/features/**/*.ts"],
      exclude: ["**/*.test.*", "src/lib/types.ts", "src/features/**/types.ts"],
    },
  },
});
