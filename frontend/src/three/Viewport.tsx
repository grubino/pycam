import { useEffect, useMemo, useRef } from "react"
import type { ComponentRef, RefObject } from "react"
import { Canvas, useThree } from "@react-three/fiber"
import { OrbitControls } from "@react-three/drei"
import * as THREE from "three"
import { Loader2, Maximize, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import type {
  GeometryPayload,
  Job,
  SimulationResult,
  ToolpathResult,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"
import { buildToolpathSegments } from "@/three/toolpathSegments"

interface SceneBounds {
  min: [number, number, number]
  max: [number, number, number]
}

const DEFAULT_BOUNDS: SceneBounds = { min: [-15, -15, 0], max: [15, 15, 10] }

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
      const positions = new Float32Array(geometry.triangles.length * 9)
      let offset = 0
      for (const triangle of geometry.triangles) {
        for (const point of triangle) {
          positions[offset] = point[0]
          positions[offset + 1] = point[1]
          positions[offset + 2] = point[2]
          offset += 3
        }
      }
      const bufferGeometry = new THREE.BufferGeometry()
      bufferGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3))
      bufferGeometry.computeVertexNormals()
      return { meshGeometry: bufferGeometry, lineGeometry: null }
    }
    const positions: number[] = []
    for (const polygon of geometry.polygons) {
      const points = polygon.points
      const edgeCount = polygon.closed ? points.length : points.length - 1
      for (let index = 0; index < edgeCount; index += 1) {
        const start = points[index]
        const end = points[(index + 1) % points.length]
        positions.push(start[0], start[1], start[2], end[0], end[1], end[2])
      }
    }
    const bufferGeometry = new THREE.BufferGeometry()
    bufferGeometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3))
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

function ToolpathLayer({ result }: { result: ToolpathResult }) {
  const segments = useMemo(() => buildToolpathSegments(result.moves), [result])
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
  simulation,
  bounds,
  fitKey,
}: {
  geometryEntries: [string, GeometryPayload][]
  result: ToolpathResult | null
  simulation: SimulationResult | null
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
      {result ? <ToolpathLayer result={result} /> : null}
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

function JobProgressCard({ job }: { job: Job }) {
  return (
    <div className="pointer-events-none absolute bottom-8 left-1/2 w-80 -translate-x-1/2 rounded-lg border bg-background/90 p-3 text-xs shadow-lg backdrop-blur">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium capitalize">{job.kind.replace("_", " ")}</span>
        <span className="text-muted-foreground">{job.status}</span>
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
  const simulations = useCamStore((state) => state.simulations)
  const visibleSimulation = useCamStore((state) => state.visibleSimulation)
  const simulating = useCamStore((state) => state.simulating)

  const result = visibleToolpath ? toolpathResults[visibleToolpath] : undefined
  const simulation = visibleSimulation ? simulations[visibleSimulation] : undefined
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
    return combined
  }, [geometryEntries, result, simulation])

  const isEmpty = geometryEntries.length === 0 && !result && !simulation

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
          simulation={simulation ?? null}
          bounds={bounds}
          fitKey={fitRequest}
        />
      </Canvas>

      <div className="pointer-events-none absolute top-3 left-3 flex flex-col items-start gap-2">
        {visibleToolpath && result ? <ToolpathHud name={visibleToolpath} result={result} /> : null}
        {visibleSimulation && simulation ? (
          <SimulationHud name={visibleSimulation} result={simulation} />
        ) : null}
        {simulating ? (
          <Badge variant="secondary">
            <Loader2 className="size-3 animate-spin" />
            Simulating...
          </Badge>
        ) : null}
        {geometryLoading ? <Badge variant="secondary">Loading geometry...</Badge> : null}
        {isEmpty && !geometryLoading ? (
          <div className="rounded-lg border bg-background/80 px-3 py-2 text-xs text-muted-foreground shadow-lg backdrop-blur">
            Import a model (STL, DXF or SVG) from the Models section to get started.
          </div>
        ) : null}
      </div>

      <div className="pointer-events-none absolute bottom-3 left-3 flex items-center gap-2">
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
      </div>

      {activeJob ? <JobProgressCard job={activeJob} /> : null}
    </div>
  )
}