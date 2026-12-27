import type {
  GCodeBackplot,
  GeometryBounds,
  GeometryJson,
  GeometryPayload,
  SimulationResult,
  ToolpathResult,
} from "@/api/types"

export const BINARY_MEDIA_TYPE = "application/vnd.pycam.binary"

type TypedArray =
  | Float32Array
  | Float64Array
  | Uint32Array
  | Uint16Array
  | Uint8Array
  | Int32Array

export interface BinaryBufferEntry {
  name: string
  dtype: "f32" | "f64" | "u32" | "u16" | "u8" | "i32"
  count: number
  offset: number
}

export interface BinaryMetadata {
  kind: string
  buffers: BinaryBufferEntry[]
  [key: string]: unknown
}

export interface DecodedContainer {
  version: number
  containerKind: number
  metadata: BinaryMetadata
  buffers: Record<string, TypedArray>
}

const HEADER_SIZE = 12
const ALIGNMENT = 4

interface DtypeInfo {
  size: number
  Ctor: new (buffer: ArrayBuffer, byteOffset: number, length: number) => TypedArray
}

const DTYPE_INFO: Record<BinaryBufferEntry["dtype"], DtypeInfo> = {
  f32: { size: 4, Ctor: Float32Array },
  f64: { size: 8, Ctor: Float64Array },
  u32: { size: 4, Ctor: Uint32Array },
  u16: { size: 2, Ctor: Uint16Array },
  u8: { size: 1, Ctor: Uint8Array },
  i32: { size: 4, Ctor: Int32Array },
}

function aligned(value: number): number {
  const remainder = value % ALIGNMENT
  return remainder === 0 ? value : value + ALIGNMENT - remainder
}

export function decodeContainer(data: ArrayBuffer): DecodedContainer {
  if (data.byteLength < HEADER_SIZE) {
    throw new Error("Truncated binary response header")
  }
  const view = new DataView(data)
  const magic = String.fromCharCode(
    view.getUint8(0),
    view.getUint8(1),
    view.getUint8(2),
    view.getUint8(3),
  )
  if (magic !== "PCBM") {
    throw new Error("Invalid binary response magic")
  }
  const version = view.getUint8(4)
  if (version !== 1) {
    throw new Error(`Unsupported binary response version: ${version}`)
  }
  const containerKind = view.getUint8(5)
  const metaLength = view.getUint32(8, true)
  const metaEnd = HEADER_SIZE + metaLength
  if (metaEnd > data.byteLength) {
    throw new Error("Truncated binary response metadata")
  }
  let metadata: BinaryMetadata
  try {
    metadata = JSON.parse(
      new TextDecoder("utf-8").decode(new Uint8Array(data, HEADER_SIZE, metaLength)),
    ) as BinaryMetadata
  } catch {
    throw new Error("Invalid binary response metadata")
  }
  if (!metadata || typeof metadata !== "object") {
    throw new Error("Invalid binary response metadata")
  }
  const payloadStart = HEADER_SIZE + aligned(metaLength)
  const buffers: Record<string, TypedArray> = {}
  for (const entry of metadata.buffers ?? []) {
    const info = DTYPE_INFO[entry.dtype]
    if (!info) {
      throw new Error(`Unknown binary buffer dtype: ${entry.dtype}`)
    }
    const offset = payloadStart + entry.offset
    const byteLength = entry.count * info.size
    if (
      !Number.isInteger(entry.offset) ||
      entry.offset < 0 ||
      offset + byteLength > data.byteLength
    ) {
      throw new Error(`Binary buffer out of range: ${entry.name}`)
    }
    if (offset % info.size !== 0) {
      throw new Error(`Unaligned binary buffer: ${entry.name}`)
    }
    buffers[entry.name] = new info.Ctor(data, offset, entry.count)
  }
  return { version, containerKind, metadata, buffers }
}

function asFloat32(buffers: Record<string, TypedArray>, name: string): Float32Array {
  const value = buffers[name]
  if (!(value instanceof Float32Array)) {
    throw new Error(`Missing Float32 binary buffer: ${name}`)
  }
  return value
}

export function decodeGeometryBinary(data: ArrayBuffer): GeometryPayload {
  const { metadata, buffers } = decodeContainer(data)
  const bounds = metadata.bounds as GeometryBounds
  const positions = asFloat32(buffers, "positions")
  if (metadata.format === "polygon") {
    const offsets = buffers.offsets
    const closed = buffers.closed
    if (!(offsets instanceof Uint32Array) || !(closed instanceof Uint8Array)) {
      throw new Error("Missing polygon geometry buffers")
    }
    return { kind: "polygon", bounds, positions, offsets, closed }
  }
  return { kind: "trimesh", bounds, positions }
}

export function normalizeGeometry(payload: GeometryPayload | GeometryJson): GeometryPayload {
  if ("positions" in payload) {
    return payload
  }
  if (payload.kind === "trimesh") {
    const triangles = payload.triangles ?? []
    const positions = new Float32Array(triangles.length * 9)
    let offset = 0
    for (const triangle of triangles) {
      for (const point of triangle) {
        positions[offset] = point[0]
        positions[offset + 1] = point[1]
        positions[offset + 2] = point[2]
        offset += 3
      }
    }
    return { kind: "trimesh", bounds: payload.bounds, positions }
  }
  const polygons = payload.polygons ?? []
  const coords: number[] = []
  const offsets: number[] = [0]
  const closed: number[] = []
  for (const polygon of polygons) {
    for (const point of polygon.points) {
      coords.push(point[0], point[1], point[2])
    }
    offsets.push(coords.length / 3)
    closed.push(polygon.closed ? 1 : 0)
  }
  return {
    kind: "polygon",
    bounds: payload.bounds,
    positions: new Float32Array(coords),
    offsets: new Uint32Array(offsets),
    closed: new Uint8Array(closed),
  }
}

function decodeMoveBuffers(buffers: Record<string, TypedArray>): {
  actions: Uint8Array
  positions: Float32Array
} {
  const actions = buffers.actions
  const positions = asFloat32(buffers, "positions")
  if (!(actions instanceof Uint8Array)) {
    throw new Error("Missing move action buffer")
  }
  return { actions, positions }
}

export function decodeToolpathBinary(data: ArrayBuffer): ToolpathResult {
  const { metadata, buffers } = decodeContainer(data)
  return {
    moves: decodeMoveBuffers(buffers),
    stats: metadata.stats as ToolpathResult["stats"],
  }
}

export function decodeBackplotBinary(data: ArrayBuffer): GCodeBackplot {
  const { metadata, buffers } = decodeContainer(data)
  const rest: Record<string, unknown> = { ...metadata }
  delete rest.buffers
  delete rest.kind
  delete rest.step_count
  delete rest.extra_steps
  return {
    ...(rest as unknown as Omit<GCodeBackplot, "moves">),
    moves: decodeMoveBuffers(buffers),
  }
}

export function decodeSimulationBinary(data: ArrayBuffer): SimulationResult {
  const { metadata, buffers } = decodeContainer(data)
  const heights = asFloat32(buffers, "heights")
  const rest: Record<string, unknown> = { ...metadata }
  delete rest.buffers
  delete rest.kind
  delete rest.height_count
  return {
    ...(rest as unknown as Omit<SimulationResult, "heights">),
    heights,
  }
}

export function isBinaryMoves(
  moves: ToolpathResult["moves"],
): moves is { actions: Uint8Array; positions: Float32Array } {
  return !Array.isArray(moves)
}
