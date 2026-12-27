import { expect, test } from "@playwright/test"
import fs from "node:fs"

import { cleanupProjects, expectToast } from "./helpers"

test.describe("UI polish", () => {
  test.beforeEach(async ({ request }) => {
    await cleanupProjects(request)
  })

  test("shortcut help, library export/import and offline banner", async ({
    page,
    request,
  }) => {
    const created = await request.post("/api/library/machines", {
      data: {
        name: "Portable Router",
        data: { work_area: { x: 400, y: 300, z: 100 }, max_feed: 1500 },
      },
    })
    expect(created.status()).toBe(201)
    await page.goto("/", { waitUntil: "domcontentloaded" })
    await expect(page.getByText("Start a CAM project")).toBeVisible()

    // ? opens the shortcut cheat sheet and Escape closes it.
    await page.locator("body").press("?")
    const shortcuts = page.getByRole("dialog").filter({ hasText: "Keyboard shortcuts" })
    await expect(shortcuts).toBeVisible()
    await expect(shortcuts.getByText("Save project")).toBeVisible()
    await page.keyboard.press("Escape")
    await expect(shortcuts).toHaveCount(0)

    // Export custom library JSON, delete the custom item, then import it back.
    await page.getByRole("button", { name: "New project" }).last().click()
    const dialog = page.getByRole("dialog").filter({ hasText: "New project" })
    await dialog.waitFor()
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      dialog.getByRole("button", { name: "Export library" }).click(),
    ])
    await expectToast(page, "Custom library exported")
    expect(download.suggestedFilename()).toBe("pycam-library.json")
    const exportPath = await download.path()
    const exported = JSON.parse(fs.readFileSync(exportPath, "utf8"))
    expect(exported.items.some((item: { id: string }) => item.id === "portable_router")).toBe(
      true,
    )
    expect(
      (await request.delete("/api/library/machines/portable_router")).status(),
    ).toBe(204)
    await expect(
      (await (await request.get("/api/library")).json()).custom.machines,
    ).not.toContain("portable_router")

    await dialog
      .locator('input[type="file"][accept*=".json"]')
      .setInputFiles(exportPath)
    await expectToast(page, /Library imported: 1 added/)
    let library = await (await request.get("/api/library")).json()
    expect(library.custom.machines).toContain("portable_router")
    await dialog.getByRole("button", { name: "Cancel" }).click()
    await dialog.waitFor({ state: "detached" })

    // Offline event shows the connection banner; online hides it.
    await page.evaluate(() => window.dispatchEvent(new Event("offline")))
    const banner = page.getByRole("status").filter({
      hasText: "Connection to the PyCAM backend was lost",
    })
    await expect(banner).toBeVisible()
    await page.evaluate(() => window.dispatchEvent(new Event("online")))
    await expect(banner).toHaveCount(0)
    library = await (await request.get("/api/library")).json()
    expect(library.machines.portable_router).toBeTruthy()
  })
})
