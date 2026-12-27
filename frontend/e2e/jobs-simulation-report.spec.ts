import { expect, test } from "@playwright/test"
import fs from "node:fs"

import {
  BOX0_STL,
  cleanupProjects,
  createTemplateProject,
  expectToast,
  openProjectByName,
  uniqueName,
  waitForProjectName,
} from "./helpers"

test.describe("background jobs, simulation and reports", () => {
  test.beforeEach(async ({ request }) => {
    await cleanupProjects(request)
  })

  test("generate, simulate, reload persistence, reports and job history", async ({
    page,
    request,
  }) => {
    const name = uniqueName("SimJob")
    const safeName = name.replace(/[^A-Za-z0-9_.-]+/g, "_").replace(/^[_.]+|[_.]+$/g, "")
    await createTemplateProject(request, name)
    await openProjectByName(page, name)
    const binaryResponses: string[] = []
    page.on("response", (response) => {
      if (response.url().includes("/geometry")) {
        binaryResponses.push(response.headers()["content-type"] ?? "")
      }
    })
    const sidebar = page.locator("aside").first()
    await page.locator('input[type="file"][accept*=".stl"]').setInputFiles(BOX0_STL)
    await expectToast(page, /Imported Box0\.stl/)
    await sidebar.getByText("roughing", { exact: true }).click()
    await page.getByRole("button", { name: "Generate toolpath", exact: true }).click()
    await expectToast(page, 'Toolpath "roughing" generated')

    await page.getByRole("button", { name: "Simulate material removal" }).click()
    await expectToast(page, /Simulation of "roughing" finished/)
    await expect(page.getByText("Verified", { exact: true }).first()).toBeVisible()
    expect(binaryResponses.some((type) => type.includes("application/vnd.pycam.binary"))).toBe(
      true,
    )

    await page.reload({ waitUntil: "domcontentloaded" })
    await waitForProjectName(page, name)
    await page.locator("aside").first().getByText("roughing", { exact: true }).click()
    await expect(page.getByText("Simulation result")).toBeVisible()
    await expect(page.getByText("Verified", { exact: true }).first()).toBeVisible()

    const [htmlDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "HTML report" }).click(),
    ])
    await expectToast(page, /Verification report downloaded/)
    expect(htmlDownload.suggestedFilename()).toBe(`${safeName}_roughing_verification.html`)
    const html = fs.readFileSync(await htmlDownload.path(), "utf8")
    expect(html).toContain("Verification Report")
    expect(html).toContain("PASS")

    const [jsonDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "JSON report" }).click(),
    ])
    expect(jsonDownload.suggestedFilename()).toBe(`${safeName}_roughing_verification.json`)
    const jsonReport = JSON.parse(fs.readFileSync(await jsonDownload.path(), "utf8"))
    expect(jsonReport.report_type).toBe("verification")

    const project = ((await (await request.get("/api/projects")).json()) as { id: string }[])[0]
    const jobs = (await (await request.get(`/api/jobs?project_id=${project.id}`)).json()) as {
      kind: string
      status: string
    }[]
    const reportJobs = jobs.filter((job) => job.kind === "verification_report")
    expect(reportJobs).toHaveLength(2)
    expect(reportJobs.every((job) => job.status === "completed")).toBe(true)

    // Job history dialog lists completed jobs, downloads reports and clears.
    await page.getByRole("button", { name: "Job history" }).click()
    const dialog = page.getByRole("dialog").filter({ hasText: "Job history" })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByText("Verification report").first()).toBeVisible()
    const [historyDownload] = await Promise.all([
      page.waitForEvent("download"),
      dialog.getByRole("button", { name: "Report" }).first().click(),
    ])
    expect(historyDownload.suggestedFilename()).toMatch(/verification\.(html|json)$/)
    await dialog.getByRole("button", { name: "Clear completed" }).click()
    await expectToast(page, "Job history cleared")
    await expect(dialog.getByText("No jobs yet for this project.")).toBeVisible()
  })
})
