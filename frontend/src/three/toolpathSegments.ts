import { Color } from "three"

import type { BinaryMoveSet, ToolpathMoves, ToolpathStep } from "@/api/types"

export type Vec3 = [number, number, number]

export interface ToolpathSegments {
  cutPositions: number[]
  cutColors: number[]
  rapidPositions: number[]
  zRange: { min: number; max: number } | null
}

const MOVE_ACTIONS = new Set([0, 1, 2])
const SAFETY_ACTION = 3

function samePoint(a: Vec3, b: Vec3): boolean {
  return (
    Math.abs(a[0] - b[0]) < 1e-7 && Math.abs(a[1] - b[1]) < 1e-7 && Math.abs(a[2] - b[2]) < 1e-7
  )
}

function buildFromSteps(moves: ToolpathStep[]): ToolpathSegments {
  let minZ = Infinity
  let maxZ = -Infinity
  for (const step of moves) {
    if (MOVE_ACTIONS.has(step.action) && step.position) {
      const z = step.position[2]
      if (z < minZ) minZ = z
      if (z > maxZ) maxZ = z
    }
  }
  const zRange = Number.isFinite(minZ) ? { min: minZ, max: maxZ } : null
  const safeZ = zRange ? zRange.max + Math.max(2, (zRange.max - zRange.min) * 0.25) : 10

  const cutPairs: [Vec3, Vec3][] = []
  const rapidPairs: [Vec3, Vec3][] = []
  const addRapid = (a: Vec3, b: Vec3) => {
    if (!samePoint(a, b)) {
      rapidPairs.push([a, b])
    }
  }

  let current: Vec3 | null = null
  let pendingSafety = false
  for (const step of moves) {
    if (step.action === SAFETY_ACTION) {
      pendingSafety = true
      continue
    }
    if (!MOVE_ACTIONS.has(step.action) || !step.position) {
      continue
    }
    const position: Vec3 = step.position
    if (!current) {
      current = position
      continue
    }
    if (pendingSafety) {
      // retract to safety height, travel horizontally and plunge down again
      const upFrom: Vec3 = [current[0], current[1], safeZ]
      const upTo: Vec3 = [position[0], position[1], safeZ]
      addRapid(current, upFrom)
      addRapid(upFrom, upTo)
      addRapid(upTo, position)
      pendingSafety = false
      current = position
      continue
    }
    if (step.action === 1) {
      addRapid(current, position)
    } else if (!samePoint(current, position)) {
      cutPairs.push([current, position])
    }
    current = position
  }

  const cutPositions: number[] = []
  const cutColors: number[] = []
  if (cutPairs.length > 0 && zRange) {
    const deepColor = new Color("#22d3ee")
    const shallowColor = new Color("#f59e0b")
    const color = new Color()
    const span = zRange.max - zRange.min
    for (const [a, b] of cutPairs) {
      const midZ = (a[2] + b[2]) / 2
      const t = span > 0 ? Math.min(1, Math.max(0, (midZ - zRange.min) / span)) : 0
      color.copy(deepColor).lerp(shallowColor, t)
      cutPositions.push(a[0], a[1], a[2], b[0], b[1], b[2])
      cutColors.push(color.r, color.g, color.b, color.r, color.g, color.b)
    }
  }

  const rapidPositions: number[] = []
  for (const [a, b] of rapidPairs) {
    rapidPositions.push(a[0], a[1], a[2], b[0], b[1], b[2])
  }

  return { cutPositions, cutColors, rapidPositions, zRange }
}

function buildFromBinary(moves: BinaryMoveSet): ToolpathSegments {
  const { actions, positions } = moves
  const count = Math.min(actions.length, Math.floor(positions.length / 3))
  let minZ = Infinity
  let maxZ = -Infinity
  for (let index = 0; index < count; index += 1) {
    const action = actions[index]
    if (action <= 2) {
      const z = positions[index * 3 + 2]
      if (z < minZ) minZ = z
      if (z > maxZ) maxZ = z
    }
  }
  const zRange = Number.isFinite(minZ) ? { min: minZ, max: maxZ } : null
  const safeZ = zRange ? zRange.max + Math.max(2, (zRange.max - zRange.min) * 0.25) : 10
  const cutPositions: number[] = []
  const cutColors: number[] = []
  const rapidPositions: number[] = []
  const deepColor = new Color("#22d3ee")
  const shallowColor = new Color("#f59e0b")
  const color = new Color()
  const span = zRange ? zRange.max - zRange.min : 0
  let currentX = 0
  let currentY = 0
  let currentZ = 0
  let hasCurrent = false
  let pendingSafety = false
  const addRapid = (ax: number, ay: number, az: number, bx: number, by: number, bz: number) => {
    if (
      Math.abs(ax - bx) < 1e-7 &&
      Math.abs(ay - by) < 1e-7 &&
      Math.abs(az - bz) < 1e-7
    ) {
      return
    }
    rapidPositions.push(ax, ay, az, bx, by, bz)
  }
  for (let index = 0; index < count; index += 1) {
    const action = actions[index]
    if (action === SAFETY_ACTION) {
      pendingSafety = true
      continue
    }
    if (action > 2) continue
    const x = positions[index * 3]
    const y = positions[index * 3 + 1]
    const z = positions[index * 3 + 2]
    if (!hasCurrent) {
      currentX = x
      currentY = y
      currentZ = z
      hasCurrent = true
      continue
    }
    if (pendingSafety) {
      addRapid(currentX, currentY, currentZ, currentX, currentY, safeZ)
      addRapid(currentX, currentY, safeZ, x, y, safeZ)
      addRapid(x, y, safeZ, x, y, z)
      pendingSafety = false
      currentX = x
      currentY = y
      currentZ = z
      continue
    }
    if (action === 1) {
      addRapid(currentX, currentY, currentZ, x, y, z)
    } else if (
      !(
        Math.abs(currentX - x) < 1e-7 &&
        Math.abs(currentY - y) < 1e-7 &&
        Math.abs(currentZ - z) < 1e-7
      )
    ) {
      if (zRange) {
        const t = span > 0 ? Math.min(1, Math.max(0, ((currentZ + z) / 2 - zRange.min) / span)) : 0
        color.copy(deepColor).lerp(shallowColor, t)
        cutColors.push(color.r, color.g, color.b, color.r, color.g, color.b)
      }
      cutPositions.push(currentX, currentY, currentZ, x, y, z)
    }
    currentX = x
    currentY = y
    currentZ = z
  }
  return { cutPositions, cutColors, rapidPositions, zRange }
}

export function buildToolpathSegments(moves: ToolpathMoves): ToolpathSegments {
  return Array.isArray(moves) ? buildFromSteps(moves) : buildFromBinary(moves)
}
