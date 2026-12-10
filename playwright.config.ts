import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  workers: 2,
  reporter: "list",
  use: {
    baseURL: process.env.ADPILOT_E2E_URL || "http://127.0.0.1:8010",
    viewport: { width: 1440, height: 970 },
    launchOptions: process.env.PLAYWRIGHT_CHROME ? { executablePath: process.env.PLAYWRIGHT_CHROME } : {},
    trace: "retain-on-failure",
  },
});
