import { defineConfig, devices } from "@playwright/test"

const port = process.env.E2E_PORT ?? "8010"
const baseURL = process.env.E2E_BASE_URL ?? `http://127.0.0.1:${port}`
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI
    ? [["list"], ["html", { open: "never" }]]
    : [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    launchOptions: executablePath ? { executablePath } : {},
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: "bash e2e/start-server.sh",
        url: `${baseURL}/api/health`,
        timeout: 60_000,
        reuseExistingServer: false,
        env: { ...process.env, E2E_PORT: port },
      },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
})
