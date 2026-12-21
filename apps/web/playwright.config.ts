import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    channel: "msedge",
    headless: true,
    actionTimeout: 10000,
    viewport: { width: 1440, height: 1000 },
  },
  reporter: "list",
  timeout: 60000,
});
