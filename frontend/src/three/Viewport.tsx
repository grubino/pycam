import { useEffect, useMemo, useRef, useState } from "react"
import type { ComponentRef, RefObject } from "react"
import { Canvas, useFrame, useThree } from "@react-three/fiber"
import { OrbitControls } from "@react-three/drei"
import * as THREE from "three"
import { Loader2, Maximize, Pause, Play, Square, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import type {
  GCodeBackplot,
  GeometryPayload,
  Job,
  SimulationResult,
  TimelineResult,
  ToolpathResult,
} from "@/api/types"
import { jobKindLabel, useCamStore } from "@/store/camStore"
import { findSegmentAt, formatTimelineTime, positionAtTime } from "@/three/timelinePlayback"
import { buildToolpathSegments } from "@/three/toolpathSegments"

interface SceneBounds {
  min: [number, number, number]
  max: [number, number, number]
}

const DEFAULT_BOUNDS: SceneBounds = { min: [-15, -15, 0], max: [15, 15, 10] }

const PLAYBACK_SPEEDS = [0.5, 1, 2, 4, 8]

interface PlaybackClock {
  time: number
  playing: boolean
  speed: number
}

type OrbitControlsRef = ComponentRef<typeof OrbitControls>

function includeBounds(
  current: SceneBounds | null,
  bounds: { min: (number | null)[]; max: (number | null)[] },
): SceneBounds | null {
  const min: [number, number, number] = [
    bounds.min[0] ?? 0,
    bounds.min[1] ?? 0,
    bounds.min[2] ?? 0,
  ]
  const max: [number, number, number] = [
    bounds.max[0] ?? 0,
    bounds.max[1] ?? 0,
    bounds.max[2] ?? 0,
  ]
  if (!current) {
    return { min, max }
  }
  return {
    min: [
      Math.min(current.min[0], min[0]),
      Math.min(current.min[1], min[1]),
      Math.min(current.min[2], min[2]),
    ],
    max: [
      Math.max(current.max[0], max[0]),
      Math.max(current.max[1], max[1]),
      Math.max(current.max[2], max[2]),
    ],
  }
}

function ModelMesh({ geometry }: { geometry: GeometryPayload }) {
  const built = useMemo(() => {
    if (geometry.kind === "trimesh") {
      const bufferGeometry = new THREE.BufferGeometry()
      bufferGeometry.setAttribute("position", new THREE.BufferAttribute(geometry.positions, 3))
      bufferGeometry.computeVertexNormals()
      return { meshGeometry: bufferGeometry, lineGeometry: null }
    }
    const { positions: coords, offsets, closed } = geometry
    const linePositions: number[] = []
    for (let polygonIndex = 0; polygonIndex < closed.length; polygonIndex += 1) {
      const startOffset = offsets[polygonIndex]
      const endOffset = offsets[polygonIndex + 1]
      const pointCount = endOffset - startOffset
      if (pointCount < 2) continue
      const edgeCount = closed[polygonIndex] ? pointCount : pointCount - 1
      for (let edge = 0; edge < edgeCount; edge += 1) {
        const start = startOffset + edge
        const end = startOffset + ((edge + 1) % pointCount)
        linePositions.push(
          coords[start * 3], coords[start * 3 + 1], coords[start * 3 + 2],
          coords[end * 3], coords[end * 3 + 1], coords[end * 3 + 2],
        )
      }
    }
    const bufferGeometry = new THREE.BufferGeometry()
    bufferGeometry.setAttribute("position", new THREE.Float32BufferAttribute(linePositions, 3))
    return { meshGeometry: null, lineGeometry: bufferGeometry }
  }, [geometry])

  useEffect(() => {
    return () => {
      built.meshGeometry?.dispose()
      built.lineGeometry?.dispose()
    }
  }, [built])

  return (
    <group>
      {built.meshGeometry ? (
        <mesh geometry={built.meshGeometry}>
          <meshStandardMaterial
            color="#9fb2c8"
            roughness={0.55}
            metalness={0.3}
            flatShading
            side={THREE.DoubleSide}
          />
        </mesh>
      ) : null}
      {built.lineGeometry ? (
        <lineSegments geometry={built.lineGeometry}>
          <lineBasicMaterial color="#a78bfa" />
        </lineSegments>
      ) : null}
    </group>
  )
}

function ToolpathLayer({ moves }: { moves: ToolpathResult["moves"] }) {
  // moves may be JSON steps (fallback) or binary typed arrays from the server.
  const segments = useMemo(() => buildToolpathSegments(moves), [moves])
  const cutGeometry = useMemo(() => {
    if (segments.cutPositions.length === 0) return null
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(segments.cutPositions, 3))
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(segments.cutColors, 3))
    return geometry
  }, [segments])
  const rapidGeometry = useMemo(() => {
    if (segments.rapidPositions.length === 0) return null
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(segments.rapidPositions, 3))
    return geometry
  }, [segments])

  useEffect(() => {
    return () => {
      cutGeometry?.dispose()
      rapidGeometry?.dispose()
    }
  }, [cutGeometry, rapidGeometry])

  return (
    <group>
      {rapidGeometry ? (
        <lineSegments geometry={rapidGeometry}>
          <lineBasicMaterial color="#64748b" transparent opacity={0.35} depthWrite={false} />
        </lineSegments>
      ) : null}
      {cutGeometry ? (
        <lineSegments geometry={cutGeometry}>
          <lineBasicMaterial vertexColors toneMapped={false} />
        </lineSegments>
      ) : null}
    </group>
  )
}

function SimulationMesh({ result }: { result: SimulationResult }) {
  const built = useMemo(() => {
    const { nx, ny, cell_size, lower, top_z, floor_z } = result.grid
    const heights = result.heights
    const positions = new Float32Array(nx * ny * 3)
    const colors = new Float32Array(nx * ny * 3)
    const deep = new THREE.Color("#3b82f6")
    const top = new THREE.Color("#e2e8f0")
    const color = new THREE.Color()
    const span = Math.max(top_z - floor_z, 1e-9)
    for (let j = 0; j < ny; j += 1) {
      for (let i = 0; i < nx; i += 1) {
        const index = j * nx + i
        const height = heights[index] ?? top_z
        positions[index * 3] = lower[0] + (i + 0.5) * cell_size[0]
        positions[index * 3 + 1] = lower[1] + (j + 0.5) * cell_size[1]
        positions[index * 3 + 2] = height
        const t = Math.min(1, Math.max(0, (height - floor_z) / span))
        color.copy(deep).lerp(top, t)
        colors[index * 3] = color.r
        colors[index * 3 + 1] = color.g
        colors[index * 3 + 2] = color.b
      }
    }
    const indices: number[] = []
    for (let j = 0; j < ny - 1; j += 1) {
      for (let i = 0; i < nx - 1; i += 1) {
        const a = j * nx + i
        const b = a + 1
        const c = a + nx
        const d = c + 1
        indices.push(a, b, c, b, d, c)
      }
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3))
    geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3))
    geometry.setIndex(indices)
    geometry.computeVertexNormals()
    return geometry
  }, [result])

  useEffect(() => {
    return () => {
      built.dispose()
    }
  }, [built])

  return (
    <mesh geometry={built}>
      <meshStandardMaterial
        vertexColors
        roughness={0.6}
        metalness={0.15}
        side={THREE.DoubleSide}
      />
    </mesh>
  )
}

function SimulationHud({ name, result }: { name: string; result: SimulationResult }) {
  const hide = useCamStore((state) => state.clearVisibleSimulation)
  const stats = result.stats
  const verification = result.verification
  return (
    <div className="pointer-events-auto w-72 rounded-lg border bg-background/85 p-3 text-xs shadow-lg backdrop-blur">
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate font-medium">Simulation: {name}</span>
          <span className="text-muted-foreground">
            {result.grid.nx}×{result.grid.ny} cells · removed{" "}
            {(stats.removed_volume / 1000).toFixed(2)} cm³ (
            {stats.removed_percent.toFixed(1)}%)
          </span>
          <span className="text-muted-foreground">
            gouge {verification.max_gouge.toFixed(2)} mm · leftover{" "}
            {verification.max_leftover.toFixed(2)} mm
          </span>
        </div>
        <div className="flex items-center gap-1">
          <Badge variant={verification.passed ? "default" : "destructive"}>
            {verification.passed ? "Verified" : "Review"}
          </Badge>
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={hide}
            title="Hide simulation"
            aria-label="Hide simulation"
          >
            <X />
          </Button>
        </div>
      </div>
      {verification.machine ? (
        <p
          className={
            verification.machine.fits ? "mt-1 text-muted-foreground" : "mt-1 text-destructive"
          }
        >
          Machine {verification.machine.machine}:{" "}
          {verification.machine.fits ? "fits work envelope" : "exceeds work envelope"}
        </p>
      ) : null}
      <div className="mt-2 flex items-center gap-2">
        <span className="text-muted-foreground">deep</span>
        <div className="h-1.5 flex-1 rounded-full bg-gradient-to-r from-blue-500 to-slate-200" />
        <span className="text-muted-foreground">stock top</span>
      </div>
    </div>
  )
}

function CutterMarker({
  timeline,
  clockRef,
}: {
  timeline: TimelineResult
  clockRef: RefObject<PlaybackClock>
}) {
  const groupRef = useRef<THREE.Group>(null)
  const defaultTool = timeline.tool
  const [activeToolId, setActiveToolId] = useState<number | null>(
    defaultTool?.tool_id ?? null,
  )
  const activeToolIdRef = useRef<number | null>(activeToolId)
  useFrame(() => {
    const group = groupRef.current
    if (!group) return
    const time = clockRef.current?.time ?? 0
    const position = positionAtTime(timeline, time)
    group.position.set(position[0], position[1], position[2])
    const segment = findSegmentAt(timeline, time)
    const segmentToolId = segment?.tool_id ?? defaultTool?.tool_id ?? null
    if (segmentToolId !== activeToolIdRef.current) {
      activeToolIdRef.current = segmentToolId
      setActiveToolId(segmentToolId)
    }
  })
  const tool =
    (activeToolId !== null ? timeline.tools?.[String(activeToolId)] : undefined) ??
    defaultTool
  if (!tool) {
    return (
      <group ref={groupRef}>
        <mesh>
          <sphereGeometry args={[0.8, 16, 12]} />
          <meshStandardMaterial color="#fbbf24" emissive="#b45309" emissiveIntensity={0.4} />
        </mesh>
      </group>
    )
  }
  const radius = Math.max(tool.radius, 0.05)
  const height = Math.max(tool.height, radius * 1.5)
  if (tool.shape === "ball_nose") {
    return (
      <group ref={groupRef}>
        <mesh position={[0, 0, radius]}>
          <sphereGeometry args={[radius, 24, 16]} />
          <meshStandardMaterial
            color="#f59e0b"
            emissive="#b45309"
            emissiveIntensity={0.35}
            transparent
            opacity={0.9}
          />
        </mesh>
        <mesh position={[0, 0, radius * 2 + height / 2]}>
          <cylinderGeometry args={[radius * 0.55, radius * 0.55, height, 20]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.6} roughness={0.35} />
        </mesh>
      </group>
    )
  }
  if (tool.shape === "torus" && tool.toroid_radius) {
    const corner = Math.min(tool.toroid_radius, radius)
    return (
      <group ref={groupRef}>
        <mesh position={[0, 0, corner]}>
          <torusGeometry args={[Math.max(radius - corner, 0.001), corner, 12, 28]} />
          <meshStandardMaterial
            color="#f59e0b"
            emissive="#b45309"
            emissiveIntensity={0.35}
            transparent
            opacity={0.9}
          />
        </mesh>
        <mesh position={[0, 0, corner + height / 2]}>
          <cylinderGeometry args={[radius, radius, height, 24]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.6} roughness={0.35} />
        </mesh>
      </group>
    )
  }
  return (
    <group ref={groupRef}>
      <mesh position={[0, 0, height / 2]}>
        <cylinderGeometry args={[radius, radius, height, 24]} />
        <meshStandardMaterial
          color="#f59e0b"
          emissive="#b45309"
          emissiveIntensity={0.35}
          transparent
          opacity={0.9}
        />
      </mesh>
    </group>
  )
}

function PlaybackBar({
  timeline,
  playing,
  speed,
  displayTime,
  onTogglePlay,
  onSeek,
  onSpeedChange,
}: {
  timeline: TimelineResult
  playing: boolean
  speed: number
  displayTime: number
  onTogglePlay: () => void
  onSeek: (value: number) => void
  onSpeedChange: (value: number) => void
}) {
  const total = Math.max(timeline.total_seconds, 0.01)
  return (
    <div className="pointer-events-auto flex items-center gap-2 rounded-lg border bg-background/85 px-3 py-2 text-xs shadow-lg backdrop-blur">
      <Button
        variant="outline"
        size="icon-sm"
        onClick={onTogglePlay}
        title={playing ? "Pause" : "Play"}
        aria-label={playing ? "Pause" : "Play"}
      >
        {playing ? <Pause /> : <Play />}
      </Button>
      <span className="w-[96px] whitespace-nowrap tabular-nums" aria-label="Playback time">
        {formatTimelineTime(displayTime)} / {formatTimelineTime(timeline.total_seconds)}
      </span>
      <input
        type="range"
        min={0}
        max={total}
        step={0.01}
        value={Math.min(displayTime, total)}
        onChange={(event) => onSeek(Number(event.target.value))}
        aria-label="Timeline position"
        className="h-1.5 w-44 cursor-pointer accent-foreground"
      />
      <select
        value={speed}
        onChange={(event) => onSpeedChange(Number(event.target.value))}
        aria-label="Playback speed"
        title="Playback speed"
        className="h-7 rounded-md border bg-background px-1.5 text-xs"
      >
        {PLAYBACK_SPEEDS.map((option) => (
          <option key={option} value={option}>
            {option}×
          </option>
        ))}
      </select>
      <span
        className="max-w-[130px] truncate text-muted-foreground"
        aria-label="Timeline machine"
        title={`Machine: ${timeline.machine ?? "default"}`}
      >
        {timeline.machine ?? "default"}
      </span>
    </div>
  )
}

function CameraRig({
  bounds,
  fitKey,
  controlsRef,
}: {
  bounds: SceneBounds | null
  fitKey: number
  controlsRef: RefObject<OrbitControlsRef | null>
}) {
  const camera = useThree((state) => state.camera)
  const lastFitKey = useRef(-1)

  /* eslint-disable react-hooks/immutability -- imperative three.js camera positioning */
  useEffect(() => {
    if (!bounds || fitKey === lastFitKey.current) return
    lastFitKey.current = fitKey
    const center = new THREE.Vector3(
      (bounds.min[0] + bounds.max[0]) / 2,
      (bounds.min[1] + bounds.max[1]) / 2,
      (bounds.min[2] + bounds.max[2]) / 2,
    )
    const size = Math.max(
      bounds.max[0] - bounds.min[0],
      bounds.max[1] - bounds.min[1],
      bounds.max[2] - bounds.min[2],
      1,
    )
    const direction = new THREE.Vector3(1.15, -1.35, 0.95).normalize()
    camera.up.set(0, 0, 1)
    camera.position.copy(center).addScaledVector(direction, size * 2.4)
    camera.near = Math.max(0.01, size / 2000)
    camera.far = Math.max(1000, size * 100)
    camera.updateProjectionMatrix()
    const controls = controlsRef.current
    if (controls) {
      controls.target.copy(center)
      controls.update()
    } else {
      camera.lookAt(center)
    }
  }, [fitKey, bounds, camera, controlsRef])
  /* eslint-enable react-hooks/immutability */

  return null
}

function SceneContent({
  geometryEntries,
  result,
  backplot,
  simulation,
  timeline,
  playbackRef,
  bounds,
  fitKey,
}: {
  geometryEntries: [string, GeometryPayload][]
  result: ToolpathResult | null
  backplot: GCodeBackplot | null
  simulation: SimulationResult | null
  timeline: TimelineResult | null
  playbackRef: RefObject<PlaybackClock>
  bounds: SceneBounds | null
  fitKey: number
}) {
  const controlsRef = useRef<OrbitControlsRef | null>(null)
  const displayBounds = bounds ?? DEFAULT_BOUNDS
  const rawSize = Math.max(
    displayBounds.max[0] - displayBounds.min[0],
    displayBounds.max[1] - displayBounds.min[1],
    displayBounds.max[2] - displayBounds.min[2],
    10,
  )
  const gridSize = Math.ceil((rawSize * 1.6) / 10) * 10
  const gridDivisions = Math.min(120, Math.max(10, Math.round(gridSize / 5)))
  const centerX = (displayBounds.min[0] + displayBounds.max[0]) / 2
  const centerY = (displayBounds.min[1] + displayBounds.max[1]) / 2
  const groundZ = displayBounds.min[2]
  const axisLength = Math.max(5, Math.min(50, rawSize * 0.5))
  const axesHelper = useMemo(() => new THREE.AxesHelper(axisLength), [axisLength])
  useEffect(() => {
    return () => {
      axesHelper.dispose()
    }
  }, [axesHelper])

  return (
    <>
      <CameraRig bounds={bounds} fitKey={fitKey} controlsRef={controlsRef} />
      <OrbitControls
        ref={controlsRef}
        makeDefault
        enableDamping
        dampingFactor={0.12}
        minDistance={0.01}
        maxDistance={gridSize * 30}
      />
      <ambientLight intensity={0.85} />
      <directionalLight position={[gridSize, -gridSize, gridSize * 1.5]} intensity={1.4} />
      <directionalLight
        position={[-gridSize * 0.8, gridSize * 0.6, gridSize]}
        intensity={0.5}
      />
      <gridHelper
        args={[gridSize, gridDivisions, "#475569", "#1e293b"]}
        rotation={[Math.PI / 2, 0, 0]}
        position={[centerX, centerY, groundZ]}
      />
      <primitive object={axesHelper} />
      {simulation ? (
        <SimulationMesh result={simulation} />
      ) : (
        geometryEntries.map(([name, geometry]) => (
          <ModelMesh key={name} geometry={geometry} />
        ))
      )}
      {result ? <ToolpathLayer moves={result.moves} /> : null}
      {backplot ? <ToolpathLayer moves={backplot.moves} /> : null}
      {timeline ? <CutterMarker timeline={timeline} clockRef={playbackRef} /> : null}
    </>
  )
}

function formatDuration(minutes: number): string {
  const totalSeconds = Math.round(minutes * 60)
  if (totalSeconds < 90) {
    return `${totalSeconds}s`
  }
  const minutesPart = Math.floor(totalSeconds / 60)
  const secondsPart = totalSeconds % 60
  return `${minutesPart}m ${secondsPart}s`
}

function ToolpathHud({ name, result }: { name: string; result: ToolpathResult }) {
  const hide = useCamStore((state) => state.clearVisibleToolpath)
  const stats = result.stats
  return (
    <div className="pointer-events-auto w-64 rounded-lg border bg-background/85 p-3 text-xs shadow-lg backdrop-blur">
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate font-medium">Toolpath: {name}</span>
          <span className="text-muted-foreground">
            {stats.move_count} moves · {stats.distance.toFixed(1)} mm ·{" "}
            {formatDuration(stats.duration_minutes)}
          </span>
        </div>
        <Button
          variant="ghost"
          size="icon-xs"
          onClick={hide}
          title="Hide toolpath"
          aria-label="Hide toolpath"
        >
          <X />
        </Button>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <span className="text-muted-foreground">deep</span>
        <div className="h-1.5 flex-1 rounded-full bg-gradient-to-r from-cyan-400 to-amber-400" />
        <span className="text-muted-foreground">shallow</span>
      </div>
    </div>
  )
}

function BackplotHud({ backplot }: { backplot: GCodeBackplot }) {
  const hide = useCamStore((state) => state.clearVisibleBackplot)
  const summary = backplot.summary
  const warnings = summary.warnings
  return (
    <div className="pointer-events-auto w-72 rounded-lg border bg-background/85 p-3 text-xs shadow-lg backdrop-blur">
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate font-medium">G-code: {backplot.filename}</span>
          <span className="text-muted-foreground">
            {summary.line_count} lines · {summary.move_count} moves ({summary.rapid_moves}{" "}
            rapid, {summary.cut_moves} cut
            {summary.arc_count > 0 ? `, ${summary.arc_count} arcs` : ""})
          </span>
          <span className="text-muted-foreground">
            {formatDuration(backplot.stats.duration_minutes)} ·{" "}
            {backplot.stats.distance.toFixed(1)} mm
            {summary.tool_count > 0 ? ` · tools T${summary.tools.join(", T")}` : ""}
          </span>
          {summary.source_units !== "mm" ? (
            <span className="text-muted-foreground">
              source units: {summary.source_units} (normalized to mm)
            </span>
          ) : null}
          {warnings.length > 0 ? (
            <span className="text-amber-500" title={warnings.join("\n")}>
              {warnings.length} import warning{warnings.length === 1 ? "" : "s"}:{" "}
              {warnings[0]}
            </span>
          ) : null}
        </div>
        <Button
          variant="ghost"
          size="icon-xs"
          onClick={hide}
          title="Hide backplot"
          aria-label="Hide backplot"
        >
          <X />
        </Button>
      </div>
    </div>
  )
}

function JobProgressCard({ job }: { job: Job }) {
  const cancelActiveJob = useCamStore((state) => state.cancelActiveJob)
  const cancellingJob = useCamStore((state) => state.cancellingJob)
  const canCancel = job.status === "queued" || job.status === "running"
  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-auto absolute bottom-8 left-1/2 w-80 -translate-x-1/2 rounded-lg border bg-background/90 p-3 text-xs shadow-lg backdrop-blur"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">{jobKindLabel(job.kind)}</span>
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">{job.status}</span>
          {canCancel ? (
            <Button
              variant="outline"
              size="xs"
              onClick={() => void cancelActiveJob()}
              disabled={cancellingJob}
              title="Cancel running job"
              aria-label="Cancel job"
            >
              {cancellingJob ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <Square className="size-3" />
              )}
              {cancellingJob ? "Cancelling..." : "Cancel"}
            </Button>
          ) : null}
        </div>
      </div>
      <p className="mt-1 truncate text-muted-foreground">{job.message ?? "Working..."}</p>
      <Progress value={job.progress ?? 0} className="mt-2 w-full" />
    </div>
  )
}

export function Viewport() {
  const geometries = useCamStore((state) => state.geometries)
  const visibleToolpath = useCamStore((state) => state.visibleToolpath)
  const toolpathResults = useCamStore((state) => state.toolpathResults)
  const fitRequest = useCamStore((state) => state.fitRequest)
  const requestFit = useCamStore((state) => state.requestFit)
  const activeJob = useCamStore((state) => state.activeJob)
  const geometryLoading = useCamStore((state) => state.geometryLoading)
  const uploadingModel = useCamStore((state) => state.uploadingModel)
  const simulations = useCamStore((state) => state.simulations)
  const visibleSimulation = useCamStore((state) => state.visibleSimulation)
  const simulating = useCamStore((state) => state.simulating)
  const timelines = useCamStore((state) => state.timelines)
  const timelineMachines = useCamStore((state) => state.timelineMachines)
  const timelineLoadingKey = useCamStore((state) => state.timelineLoadingKey)
  const timelineErrorKey = useCamStore((state) => state.timelineErrorKey)
  const loadTimeline = useCamStore((state) => state.loadTimeline)
  const dirty = useCamStore((state) => state.dirty)
  const backplots = useCamStore((state) => state.backplots)
  const visibleBackplot = useCamStore((state) => state.visibleBackplot)
  const backplotLoading = useCamStore((state) => state.backplotLoading)
  const uploadingGcode = useCamStore((state) => state.uploadingGcode)

  const result = visibleToolpath ? toolpathResults[visibleToolpath] : undefined
  const simulation = visibleSimulation ? simulations[visibleSimulation] : undefined
  const backplot = visibleBackplot ? backplots[visibleBackplot] : undefined
  const selectedTimelineMachine = visibleToolpath
    ? (timelineMachines[visibleToolpath] ?? null)
    : null
  const expectedTimelineKey = visibleToolpath
    ? `${visibleToolpath}::${selectedTimelineMachine ?? ""}`
    : null
  const cachedTimeline = expectedTimelineKey ? timelines[expectedTimelineKey] : undefined
  const timeline =
    cachedTimeline && visibleToolpath && cachedTimeline.toolpath === visibleToolpath
      ? cachedTimeline
      : undefined
  const activeTimeline = backplot?.timeline ?? timeline
  const timelineLoading = timelineLoadingKey !== null
  const geometryEntries = useMemo(
    () => Object.entries(geometries) as [string, GeometryPayload][],
    [geometries],
  )
  const bounds = useMemo(() => {
    let combined: SceneBounds | null = null
    if (simulation) {
      combined = includeBounds(combined, simulation.bounds)
    } else {
      for (const [, geometry] of geometryEntries) {
        combined = includeBounds(combined, geometry.bounds)
      }
    }
    if (result) {
      combined = includeBounds(combined, result.stats.bounds)
    }
    if (backplot) {
      combined = includeBounds(combined, backplot.stats.bounds)
    }
    return combined
  }, [geometryEntries, result, simulation, backplot])

  const isEmpty = geometryEntries.length === 0 && !result && !simulation && !backplot

  useEffect(() => {
    if (!visibleToolpath || !result) return
    if (timeline) return
    if (dirty || timelineLoading) return
    if (expectedTimelineKey && timelineErrorKey === expectedTimelineKey) return
    void loadTimeline(visibleToolpath)
  }, [
    visibleToolpath,
    result,
    timeline,
    dirty,
    timelineLoading,
    expectedTimelineKey,
    timelineErrorKey,
    loadTimeline,
  ])

  const playbackRef = useRef<PlaybackClock>({ time: 0, playing: false, speed: 1 })
  const [playback, setPlayback] = useState<{
    key: string
    playing: boolean
    time: number
  }>({ key: "", playing: false, time: 0 })
  const [speed, setSpeed] = useState(1)
  const timelineIdentity = activeTimeline
    ? `${visibleBackplot ? `backplot:${visibleBackplot}` : "toolpath"}|${activeTimeline.toolpath}|${activeTimeline.machine ?? ""}`
    : ""
  const isCurrentTimeline = playback.key === timelineIdentity
  const playing = isCurrentTimeline && playback.playing
  const displayTime = isCurrentTimeline ? playback.time : 0

  useEffect(() => {
    playbackRef.current.time = 0
    playbackRef.current.playing = false
  }, [timelineIdentity])

  useEffect(() => {
    playbackRef.current.speed = speed
  }, [speed])

  useEffect(() => {
    if (!playing || !activeTimeline) return
    const clock = playbackRef.current
    let frame = 0
    let last = performance.now()
    let lastDisplay = last
    const tick = (now: number) => {
      const delta = Math.min(0.1, (now - last) / 1000)
      last = now
      clock.time = Math.min(
        activeTimeline.total_seconds,
        clock.time + delta * Math.max(clock.speed, 0.01),
      )
      if (now - lastDisplay > 80) {
        lastDisplay = now
        setPlayback((previous) =>
          previous.key === timelineIdentity ? { ...previous, time: clock.time } : previous,
        )
      }
      if (clock.time >= activeTimeline.total_seconds) {
        clock.playing = false
        setPlayback((previous) =>
          previous.key === timelineIdentity
            ? { ...previous, playing: false, time: clock.time }
            : previous,
        )
        return
      }
      frame = requestAnimationFrame(tick)
    }
    clock.playing = true
    frame = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(frame)
      clock.playing = false
    }
  }, [playing, activeTimeline, timelineIdentity])

  const togglePlay = () => {
    if (!activeTimeline) return
    if (playing) {
      const time = playbackRef.current.time
      playbackRef.current.playing = false
      setPlayback({ key: timelineIdentity, playing: false, time })
      return
    }
    if (playbackRef.current.time >= activeTimeline.total_seconds) {
      playbackRef.current.time = 0
    }
    playbackRef.current.playing = true
    setPlayback({ key: timelineIdentity, playing: true, time: playbackRef.current.time })
  }

  const seekTimeline = (value: number) => {
    if (!activeTimeline) return
    const clamped = Math.min(Math.max(value, 0), activeTimeline.total_seconds)
    playbackRef.current.time = clamped
    setPlayback({ key: timelineIdentity, playing, time: clamped })
  }

  return (
    <div className="relative min-h-0 min-w-0 flex-1">
      <Canvas
        className="h-full w-full"
        dpr={[1, 2]}
        camera={{ position: [70, -80, 60], fov: 45, near: 0.1, far: 100000 }}
        onCreated={({ camera, controls }) => {
          camera.up.set(0, 0, 1)
          camera.lookAt(0, 0, 0)
          const orbitControls = controls as OrbitControlsRef | null
          if (orbitControls) {
            orbitControls.target.set(0, 0, 0)
            orbitControls.update()
          }
        }}
      >
        <color attach="background" args={["#0b1220"]} />
        <SceneContent
          geometryEntries={geometryEntries}
          result={result ?? null}
          backplot={backplot ?? null}
          simulation={simulation ?? null}
          timeline={activeTimeline ?? null}
          playbackRef={playbackRef}
          bounds={bounds}
          fitKey={fitRequest}
        />
      </Canvas>

      <div className="pointer-events-none absolute top-3 left-3 flex flex-col items-start gap-2">
        {visibleToolpath && result ? <ToolpathHud name={visibleToolpath} result={result} /> : null}
        {visibleBackplot && backplot ? <BackplotHud backplot={backplot} /> : null}
        {visibleSimulation && simulation ? (
          <SimulationHud name={visibleSimulation} result={simulation} />
        ) : null}
        {simulating ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            Simulating...
          </Badge>
        ) : null}
        {timelineLoading ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            Timeline...
          </Badge>
        ) : null}
        {backplotLoading ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            Loading backplot...
          </Badge>
        ) : null}
        {uploadingModel ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            <span className="max-w-56 truncate">Uploading {uploadingModel}...</span>
          </Badge>
        ) : null}
        {uploadingGcode ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            <span className="max-w-56 truncate">Uploading {uploadingGcode}...</span>
          </Badge>
        ) : null}
        {geometryLoading ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            Loading geometry...
          </Badge>
        ) : null}
        {isEmpty && !geometryLoading ? (
          <div className="rounded-lg border bg-background/80 px-3 py-2 text-xs text-muted-foreground shadow-lg backdrop-blur">
            Import a model (STL, DXF or SVG) from Models or G-code from the G-code section to
            get started.
          </div>
        ) : null}
      </div>

      <div className="pointer-events-none absolute bottom-3 left-3 right-3 flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          className="pointer-events-auto"
          onClick={requestFit}
          title="Fit camera to content"
        >
          <Maximize data-icon="inline-start" />
          Fit view
        </Button>
        {activeTimeline ? (
          <PlaybackBar
            timeline={activeTimeline}
            playing={playing}
            speed={speed}
            displayTime={displayTime}
            onTogglePlay={togglePlay}
            onSeek={seekTimeline}
            onSpeedChange={setSpeed}
          />
        ) : null}
      </div>

      {activeJob && (activeJob.status === "queued" || activeJob.status === "running") ? (
        <JobProgressCard job={activeJob} />
      ) : null}
    </div>
  )
}