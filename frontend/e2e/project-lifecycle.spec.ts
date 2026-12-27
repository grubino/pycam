import { expect, test } from "@playwright/test"
import fs from "node:fs"

import {
  cleanupProjects,
  EXAMPLE_FLOW,
  expectToast,
  PROJECT_NAME_INPUT,
  uniqueName,
  waitForProjectName,
} from "./helpers"

test.describe("project lifecycle", () => {
  test.beforeEach(async ({ request }) => {
    await cleanupProjects(request)
  })

  test("template project, unsaved guard, duplicate, YAML export and delete", async ({
    page,
  }) => {
    const name = uniqueName("Lifecycle")
    await page.goto("/", { waitUntil: "domcontentloaded" })
    await page.getByRole("button", { name: "New project" }).click()
    const dialog = page.getByRole("dialog").filter({ hasText: "New project" })
    await dialog.waitFor()
    await dialog.getByRole("radio", { name: /Aluminum rough \+ finish/ }).click()
    await page.locator("#new-project-name").fill(name)
    await dialog.getByRole("button", { name: "Create project" }).click()
    await dialog.waitFor({ state: "detached" })
    await waitForProjectName(page, name)

    // Unsaved-changes guard can be cancelled without leaving the project.
    const edited = `${name} edited`
    await page.locator(PROJECT_NAME_INPUT).fill(edited)
    await page.getByRole("button", { name: "New project" }).click()
    const guard = page.getByRole("dialog").filter({ hasText: "Unsaved changes" })
    await expect(guard).toBeVisible()
    await expect(guard).toContainText(edited)
    await guard.getByRole("button", { name: "Cancel" }).click()
    await expect(guard).toHaveCount(0)
    await waitForProjectName(page, edited)

    // Duplicate saves current edits and opens the copy.
    await page.getByRole("button", { name: "Duplicate project" }).click()
    await waitForProjectName(page, `${edited} (copy)`)
    await expectToast(page, /Duplicated project as/)

    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Export project as YAML" }).click(),
    ])
    const yamlPath = await download.path()
    const yaml = fs.readFileSync(yamlPath, "utf8")
    expect(download.suggestedFilename()).toMatch(/\.yaml$/)
    expect(yaml).toContain("machines:")
    expect(yaml).toContain("roughing_tool")

    // Delete the copy, then delete the last project back to the welcome screen.
    await page.getByRole("button", { name: "Delete project" }).click()
    let deleteDialog = page.getByRole("dialog").filter({ hasText: "Delete project?" })
    await deleteDialog.waitFor()
    await deleteDialog.getByRole("button", { name: "Delete project" }).click()
    await deleteDialog.waitFor({ state: "detached" })
    await waitForProjectName(page, edited)
    await page.getByRole("button", { name: "Delete project" }).click()
    deleteDialog = page.getByRole("dialog").filter({ hasText: "Delete project?" })
    await deleteDialog.waitFor()
    await deleteDialog.getByRole("button", { name: "Delete project" }).click()
    await deleteDialog.waitFor({ state: "detached" })
    await expect(page.getByText("Start a CAM project")).toBeVisible()
  })

  test("imports the checked-in example YAML flow", async ({ page }) => {
    await page.goto("/", { waitUntil: "domcontentloaded" })
    await expect(page.getByText("Start a CAM project")).toBeVisible()
    await page.locator('input[type="file"][accept=".yml,.yaml"]').last().setInputFiles(
      EXAMPLE_FLOW,
    )
    await expectToast(page, /Imported flow: yaml_flow_working\.yml/)
    await waitForProjectName(page, "yaml_flow_working")
  })
})
