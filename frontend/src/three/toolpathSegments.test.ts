import { describe, expect, it } from "vitest"

import type { ToolpathStep } from "@/api/types"
import { buildToolpathSegments } from "./toolpathSegments"

describe("buildToolpathSegments", () => {
  it("matches between JSON steps and binary typed arrays", () => {
    const steps: ToolpathStep[] = [
      { action: 1, position: [0, 0, 5] },
      { action: 3 },
      { action: 0, position: [0, 0, -1] },
      { action: 0, position: [10, 0, -1] },
      { action: 1, position: [10, 0, 5] },
      { action: 0, position: [10, 10, -2] },
    ]
    const actions = new Uint8Array(steps.map((step) => step.action))
    const positions = new Float32Array(steps.length * 3)
    steps.forEach((step, index) => {
      if (step.position) positions.set(step.position, index * 3)
    })
    const json = buildToolpathSegments(steps)
    const binary = buildToolpathSegments({ actions, positions })
    expect(binary.cutPositions).toEqual(json.cutPositions)
    expect(binary.rapidPositions).toEqual(json.rapidPositions)
    expect(binary.cutColors).toEqual(json.cutColors)
    expect(binary.zRange).toEqual(json.zRange)
    expect(json.cutPositions.length).toBeGreaterThan(0)
    expect(json.rapidPositions.length).toBeGreaterThan(0)
  })
})
