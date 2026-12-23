import { defineConfig } from "@playwright/test";
import shared from "./playwright.config";

const url = "http://127.0.0.1:8765";

export default defineConfig({
  ...shared,
  testDir: "./scripts",
  testMatch: "api-reference.spec.ts",
  retries: 0,
  projects: shared.projects?.filter((project) => project.name === "chromium"),
  webServer: {
    command: "python -B -m scripts.api_reference serve",
    url: url + "/docs",
    reuseExistingServer: false,
    timeout: 120000,
  },
});
