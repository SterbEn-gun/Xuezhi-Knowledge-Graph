import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e-local",
  workers: 1,
  use: {
    baseURL: process.env.XUEZHI_BASE_URL || "http://127.0.0.1:5175",
    channel: "msedge",
    headless: true,
    viewport: { width: 1440, height: 1000 },
    actionTimeout: 10000,
    screenshot: "only-on-failure",
  },
  reporter: "list",
  timeout: 70000,
});
