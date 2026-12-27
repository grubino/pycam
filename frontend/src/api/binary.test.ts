import { describe, expect, it } from "vitest"

import {
  decodeBackplotBinary,
  decodeContainer,
  decodeGeometryBinary,
  decodeSimulationBinary,
  decodeToolpathBinary,
  normalizeGeometry,
} from "./binary"

interface BufferSpec {
  name: string
  dtype: string
  bytes: Uint8Array
  count: number
}

function encode(kind: number, meta: Record<string, unknown>, buffers: BufferSpec[]): ArrayBuffer {
  const entries: unknown[] = []
  const payloads: Uint8Array[] = []
  let offset = 0
  for (const buffer of buffers) {
    entries.push({ name: buffer.name, dtype: buffer.dtype, count: buffer.count, offset })
    const padded = new Uint8Array(Math.ceil(buffer.bytes.length / 4) * 4)
    padded.set(buffer.bytes)
    payloads.push(padded)
    offset += padded.length
  }
  const metaBytes = new TextEncoder().encode(JSON.stringify({ ...meta, buffers: entries }))
  const metaPadded = new Uint8Array(Math.ceil(metaBytes.length / 4) * 4)
  metaPadded.set(metaBytes)
  const out = new Uint8Array(
    12 + metaPadded.length + payloads.reduce((sum, item) => sum + item.length, 0),
  )
  const view = new DataView(out.buffer)
  out.set(new TextEncoder().encode("PCBM"), 0)
  view.setUint8(4, 1)
  view.setUint8(5, kind)
  view.setUint32(8, metaBytes.length, true)
  out.set(metaPadded, 12)
  let cursor = 12 + metaPadded.length
  for (const payload of payloads) {
    out.set(payload, cursor)
    cursor += payload.length
  }
  return out.buffer
}

function f32(values: number[], name = "positions"): BufferSpec {
  const array = new Float32Array(values)
  return { name, dtype: "f32", bytes: new Uint8Array(array.buffer), count: array.length }
}

function u8(name: string, values: number[]): BufferSpec {
  return { name, dtype: "u8", bytes: new Uint8Array(values), count: values.length }
}

describe("binary transport decoder", () => {
  it("decodes trimesh and polygon geometry", () => {
    const trimesh = decodeGeometryBinary(encode(1, {
      kind: "geometry", format: "trimesh", bounds: { min: [0, 0, 0], max: [10, 10, 5] },
    }, [f32([0, 0, 0, 10, 0, 0, 0, 10, 0])]))
    expect(trimesh.kind).toBe("trimesh")
    expect(Array.from(trimesh.positions)).toEqual([0, 0, 0, 10, 0, 0, 0, 10, 0])
    expect(trimesh.bounds.max).toEqual([10, 10, 5])
    const offsets = new Uint32Array([0, 3])
    const polygon = decodeGeometryBinary(encode(1, {
      kind: "geometry", format: "polygon", bounds: { min: [0, 0, 1], max: [5, 5, 1] },
    }, [
      f32([0, 0, 1, 5, 0, 1, 5, 5, 1]),
      { name: "offsets", dtype: "u32", bytes: new Uint8Array(offsets.buffer), count: 2 },
      u8("closed", [1]),
    ]))
    if (polygon.kind !== "polygon") throw new Error("expected polygon")
    expect(Array.from(polygon.offsets)).toEqual([0, 3])
    expect(Array.from(polygon.closed)).toEqual([1])
    const normalized = normalizeGeometry({
      kind: "polygon", bounds: { min: [0, 0, 1], max: [5, 5, 1] },
      polygons: [{ points: [[0, 0, 1], [5, 0, 1], [5, 5, 1]], closed: true }],
    })
    expect(normalized.kind).toBe("polygon")
    expect(normalized.positions).toBeInstanceOf(Float32Array)
  })

  it("decodes toolpath, backplot and simulation payloads", () => {
    const actions = u8("actions", [1, 0, 3, 0])
    const positions = f32([0, 0, 5, 0, 0, 0, 0, 0, 0, 2, 3, -1])
    const toolpath = decodeToolpathBinary(encode(2, {
      kind: "toolpath", stats: { move_count: 3 },
    }, [actions, positions]))
    if (Array.isArray(toolpath.moves)) throw new Error("expected binary moves")
    expect(Array.from(toolpath.moves.actions)).toEqual([1, 0, 3, 0])
    expect(toolpath.stats.move_count).toBe(3)
    const backplot = decodeBackplotBinary(encode(3, {
      kind: "backplot", asset_id: "a1", filename: "x.nc", stats: { move_count: 1 },
      summary: {}, timeline: {}, step_count: 4, extra_steps: [],
    }, [actions, positions]))
    expect(backplot.asset_id).toBe("a1")
    expect(Array.isArray(backplot.moves)).toBe(false)
    const simulation = decodeSimulationBinary(encode(4, {
      kind: "simulation", toolpath: "tp", stock: "s", bounds: {}, grid: {}, stats: {},
      verification: {}, height_count: 3,
    }, [f32([1, 2, 3], "heights")]))
    expect(simulation.heights).toBeInstanceOf(Float32Array)
    expect(Array.from(simulation.heights)).toEqual([1, 2, 3])
  })

  it("rejects malformed containers", () => {
    expect(() => decodeContainer(new ArrayBuffer(4))).toThrow(/Truncated/)
    const valid = encode(1, { kind: "geometry", format: "trimesh" }, [f32([0, 0, 0])])
    const badMagic = valid.slice(0)
    new Uint8Array(badMagic)[0] = 0
    expect(() => decodeContainer(badMagic)).toThrow(/magic/)
    const badVersion = valid.slice(0)
    new DataView(badVersion).setUint8(4, 9)
    expect(() => decodeContainer(badVersion)).toThrow(/version/)
    expect(() => decodeContainer(valid.slice(0, 14))).toThrow()
  })
})
