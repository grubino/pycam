import { expect, test } from "@playwright/test"
import { fileURLToPath } from "node:url"

import { cleanupProjects, openProjectByName, uniqueName } from "./helpers"

const SAMPLE_NC = fileURLToPath(new URL("./fixtures/sample.nc", import.meta.url))

test.describe("G-code import and backplot", () => {
  test.beforeEach(async ({ request }) => {
    await cleanupProjects(request)
  })

  test("imports G-code, uses binary backplot transport and renders HUD", async ({
    page,
    request,
  }) => {
    const name = uniqueName("Backplot")
    await request.post("/api/projects", { data: { name } })
    await openProjectByName(page, name)
    const backplotTypes: string[] = []
    page.on("response", (response) => {
      if (response.url().includes("/backplot")) {
        backplotTypes.push(response.headers()["content-type"] ?? "")
      }
    })
    await page.locator('input[type="file"][accept*=".nc"]').setInputFiles(SAMPLE_NC)
    await expect(page.getByText(/Imported G-code: sample\.nc/)).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.getByText("G-code: sample.nc", { exact: true })).toBeVisible()
    expect(backplotTypes.some((type) => type.includes("application/vnd.pycam.binary"))).toBe(
      true,
    )
  })
})
