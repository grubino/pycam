import { expect } from "@playwright/test"
import type { APIRequestContext, Page } from "@playwright/test"
import { fileURLToPath } from "node:url"

export const PROJECT_NAME_INPUT = 'input[aria-label="Project name"]'
export const REPO_ROOT = fileURLToPath(new URL("../..", import.meta.url))
export const BOX0_STL = `${REPO_ROOT}/examples/Box0.stl`
export const EXAMPLE_FLOW = `${REPO_ROOT}/examples/yaml_flow_working.yml`

let counter = 0

export function uniqueName(prefix: string): string {
  counter += 1
  return `${prefix} ${Date.now().toString(36)}-${counter}`
}

export async function waitForProjectName(page: Page, name: string) {
  await page.waitForFunction(
    ({ selector, value }) =>
      (document.querySelector(selector) as HTMLInputElement | null)?.value === value,
    { selector: PROJECT_NAME_INPUT, value: name },
    { timeout: 15_000 },
  )
}

export async function expectToast(page: Page, text: string | RegExp) {
  await expect(page.getByText(text).first()).toBeVisible({ timeout: 20_000 })
}

export async function cleanupProjects(request: APIRequestContext) {
  const projects = (await (await request.get("/api/projects")).json()) as { id: string }[]
  for (const project of projects) {
    await request.delete(`/api/projects/${project.id}`)
  }
  const assets = (await (await request.get("/api/assets")).json()) as { id: string }[]
  for (const asset of assets) {
    await request.delete(`/api/assets/${asset.id}`)
  }
}

export async function createTemplateProject(
  request: APIRequestContext,
  name: string,
  template = "aluminum_rough_finish",
): Promise<string> {
  const response = await request.post("/api/projects", {
    data: { name, template },
  })
  expect(response.status()).toBe(201)
  return ((await response.json()) as { id: string }).id
}

export async function openProjectByName(page: Page, name: string) {
  await page.goto("/", { waitUntil: "domcontentloaded" })
  await waitForProjectName(page, name)
}

export async function inputIndexFor(page: Page, value: string): Promise<number> {
  return page
    .locator("input")
    .evaluateAll(
      (inputs, target) =>
        inputs.findIndex((input) => (input as HTMLInputElement).value === target),
      value,
    )
}

export async function waitForInputValue(page: Page, value: string) {
  await page.waitForFunction(
    (target) =>
      Array.from(document.querySelectorAll("input")).some(
        (input) => (input as HTMLInputElement).value === target,
      ),
    value,
    { timeout: 10_000 },
  )
}
