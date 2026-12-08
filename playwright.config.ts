import process from "node:process";
import { defineConfig } from "./frontend/node_modules/@playwright/test/index.mjs";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  use: {
    baseURL: "http://localhost:4175",
    ...(process.env.KAPO_E2E_CHANNEL
      ? { channel: process.env.KAPO_E2E_CHANNEL }
      : {}),
  },
  webServer: {
    command: "npm --prefix frontend run test:serve -- --host localhost --port 4175",
    url: "http://localhost:4175",
    reuseExistingServer: false,
    timeout: 30000,
    env: { KAPO_DEV_API_ORIGIN: "http://localhost:18080" },
  },
});
