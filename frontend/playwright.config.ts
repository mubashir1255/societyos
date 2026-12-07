import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
const py =
  process.env.SOCIETYOS_PYTHON ||
  resolve(
    "..",
    process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python",
  );
if (!existsSync(py))
  throw new Error(
    "Run local setup first, or set SOCIETYOS_PYTHON to the Python interpreter with backend dependencies.",
  );
export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  expect: { timeout: 15000 },
  workers: 1,
  fullyParallel: false,
  reporter: [
    ["list"],
    ["json", { outputFile: "../tests/results/browser-results.json" }],
  ],
  use: {
    baseURL: "http://127.0.0.1:3000",
    headless: true,
    launchOptions: { args: ["--no-sandbox"] },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `"${py}" ../backend/manage.py runserver 127.0.0.1:8000 --noreload`,
      url: "http://127.0.0.1:8000/api/health/",
      reuseExistingServer: false,
      timeout: 60000,
    },
    {
      command: "node scripts/start.mjs",
      url: "http://127.0.0.1:3000/login/",
      reuseExistingServer: false,
      timeout: 60000,
    },
  ],
});
