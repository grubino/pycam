import { expect, test } from "@playwright/test"

import {
  BOX0_STL,
  cleanupProjects,
  createTemplateProject,
  expectToast,
  inputIndexFor,
  openProjectByName,
  PROJECT_NAME_INPUT,
  uniqueName,
  waitForInputValue,
  waitForProjectName,
} from "./helpers"

test.describe("history, presets and templates", () => {
  test.beforeEach(async ({ request }) => {
    await cleanupProjects(request)
  })

  test("undo/redo, shortcuts, presets and template excluding models", async ({
    page,
    request,
  }) => {
    const name = uniqueName("History")
    await createTemplateProject(request, name)
    await openProjectByName(page, name)
    await expect(page.getByRole("button", { name: "Undo" })).toBeDisabled()
    await expect(page.getByRole("button", { name: "Redo" })).toBeDisabled()

    const renamed = `${name} renamed`
    await page.locator(PROJECT_NAME_INPUT).fill(renamed)
    await page.keyboard.press("Control+s")
    await expectToast(page, "Project saved")
    await expect(page.getByText("Unsaved", { exact: true })).toHaveCount(0)
    const saved = (await (await request.get("/api/projects")).json()) as { name: string }[]
    expect(saved.some((project) => project.name === renamed)).toBeTruthy()
    await page.getByRole("button", { name: "Undo" }).click()
    await waitForProjectName(page, name)
    await page.getByRole("button", { name: "Redo" }).click()
    await waitForProjectName(page, renamed)
    await page.keyboard.press("Control+z")
    await waitForProjectName(page, name)
    await page.keyboard.press("Control+y")
    await waitForProjectName(page, renamed)

    const sidebar = page.locator("aside").first()
    await sidebar.getByText("desktop_router", { exact: true }).click()
    const original = "Desktop 3-axis CNC router with a high-speed spindle"
    await waitForInputValue(page, original)
    const index = await inputIndexFor(page, original)
    await page.locator("input").nth(index).fill("E2E machine")
    await waitForInputValue(page, "E2E machine")
    await page.getByRole("button", { name: "Undo" }).click()
    await waitForInputValue(page, original)
    await page.getByRole("button", { name: "Redo" }).click()
    await waitForInputValue(page, "E2E machine")

    await page.getByRole("button", { name: "Add tool", exact: true }).click()
    await sidebar.getByText("tool1", { exact: true }).waitFor()
    await page.keyboard.press("Control+z")
    await sidebar.getByText("tool1", { exact: true }).waitFor({ state: "detached" })
    await page.keyboard.press("Control+Shift+z")
    await sidebar.getByText("tool1", { exact: true }).waitFor()

    await sidebar.getByText("desktop_router", { exact: true }).click()
    await page.getByRole("button", { name: "Save current as preset" }).click()
    let dialog = page.getByRole("dialog").filter({ hasText: "Save machine preset" })
    await dialog.waitFor()
    await page.locator("#preset-name").fill("E2E Router")
    await dialog.getByRole("button", { name: "Save preset" }).click()
    await dialog.waitFor({ state: "detached" })
    await expectToast(page, 'Saved machine preset "E2E Router"')
    let library = await (await request.get("/api/library")).json()
    expect(library.custom.machines).toContain("e2e_router")
    expect(library.machines.e2e_router.description).toBe("E2E machine")
    await page.getByRole("button", { name: "Delete custom preset e2e_router" }).click()
    await expectToast(page, 'Deleted custom preset "e2e_router"')
    library = await (await request.get("/api/library")).json()
    expect(library.custom.machines).not.toContain("e2e_router")

    await page.locator('input[type="file"][accept*=".stl"]').setInputFiles(BOX0_STL)
    await expectToast(page, /Imported Box0\.stl/)
    await page.getByRole("button", { name: "Save project as template" }).click()
    dialog = page.getByRole("dialog").filter({ hasText: "Save project as template" })
    await dialog.waitFor()
    await page.locator("#template-name").fill("E2E Template")
    await page.locator("#template-description").fill("Created by E2E")
    await expect(dialog.getByRole("checkbox")).not.toBeChecked()
    await dialog.getByRole("button", { name: "Save template" }).click()
    await dialog.waitFor({ state: "detached" })
    await expectToast(page, 'Saved project template "E2E Template"')
    library = await (await request.get("/api/library")).json()
    const template = library.templates.e2e_template
    expect(template.description).toBe("Created by E2E")
    expect(template.doc.models).toEqual({})
    expect(template.notes.join(" ")).toContain("Models are not included")

    const child = await request.post("/api/projects", {
      data: { name: uniqueName("From Template"), template: "e2e_template" },
    })
    expect(child.status()).toBe(201)
    const childDoc = (await child.json()).doc
    expect(childDoc.models).toEqual({})
    expect(childDoc.machines.desktop_router.description).toBe("E2E machine")
    expect(childDoc.tools.tool1).toBeTruthy()

    await page.keyboard.press("Control+s")
    await expect(page.getByText("Unsaved", { exact: true })).toHaveCount(0)
    await page.getByRole("button", { name: "New project" }).click()
    dialog = page.getByRole("dialog").filter({ hasText: "New project" })
    await dialog.waitFor()
    await expect(dialog.getByText("(custom)").first()).toBeVisible()
    await dialog.getByRole("button", { name: "Delete custom template E2E Template" }).click()
    await expectToast(page, 'Deleted custom preset "e2e_template"')
    await dialog.getByRole("button", { name: "Cancel" }).click()
    await dialog.waitFor({ state: "detached" })
    library = await (await request.get("/api/library")).json()
    expect(library.templates.e2e_template).toBeUndefined()
  })
})
