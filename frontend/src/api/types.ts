// Domain types mirroring the backend Pydantic schema (cam/domain.py).

export type CollectionKey =
  | "models"
  | "tools"
  | "materials"
  | "machines"
  | "processes"
  | "bounds"
  | "stock"
  | "tasks"
  | "toolpaths"
  | "programs"
  | "export_settings"
  | "exports"

export type ToolShape = "flat_bottom" | "ball_nose" | "torus"
export type ProcessStrategy = "slice" | "contour" | "surface" | "engrave"
export type MillingStyle = "ignore" | "conventional" | "climb"
export type GridDirection = "x" | "y" | "xy"
export type SpiralDirection = "in" | "out"
export type PocketingType = "none" | "holes" | "material"
export type PathPattern = "grid" | "spiral"
export type BoundsSpecification = "absolute" | "margins"
export type ToolBoundaryMode = "inside" | "along" | "around"
export type ModelSourceType =
  | "asset"
  | "file"
  | "url"
  | "copy"
  | "model"
  | "support_bridges"
export type SupportBridgesLayout = "grid" | "distributed"
export type DistributionStrategy = "corners" | "evenly"
export type ModelTransformationAction =
  | "scale"
  | "shift"
  | "rotate"
  | "multiply_matrix"
  | "projection"
  | "toggle_polygon_directions"
  | "revise_polygon_directions"
export type ModelScaleTarget = "factor" | "size"
export type PositionShiftTarget = "distance" | "align_min" | "align_max" | "center"
export type ToolpathSourceType = "task" | "copy"
export type ToolpathTransformationAction = "crop" | "clone" | "shift"
export type GCodeDialect = "linuxcnc" | "grbl" | "marlin"
export type FormatType = "gcode" | "model"
export type FileType = "stl"
export type LengthUnit = "metric_mm" | "imperial_inch"
export type ToolpathPathMode =
  | "exact_path"
  | "exact stop"
  | "optimize_speed"
  | "optimize_tolerance"

export interface AxesValues {
  x: number | null
  y: number | null
  z: number | null
}

export interface Limit3D {
  x: number | string
  y: number | string
  z: number | string
}

export interface PercentAxes {
  x: number | string | null
  y: number | string | null
  z: number | string | null
}

export interface GridSpec {
  distances: AxesValues
  offsets: { x: number[]; y: number[] }
}

export interface BridgeShape {
  height: number
  width: number
  length: number
}

export interface ModelSource {
  type: ModelSourceType
  asset_id?: string | null
  location?: string | null
  original?: string | null
  items?: string[]
  models?: string[]
  layout?: SupportBridgesLayout | null
  distribution?: DistributionStrategy | null
  grid?: GridSpec | null
  shape?: BridgeShape
  average_distance?: number | null
  minimum_count?: number
}

export interface ModelTransformation {
  action: ModelTransformationAction
  scale_target?: ModelScaleTarget | null
  shift_target?: PositionShiftTarget | null
  axes?: AxesValues | null
  center?: AxesValues | null
  vector?: AxesValues | null
  angle?: number | null
  matrix?: number[][] | null
}

export interface ModelDef {
  source: ModelSource
  transformations: ModelTransformation[]
}

export interface SpindleConfig {
  speed: number
  spin_up_delay: number
  spin_up_enabled: boolean
}

export interface ToolDef {
  shape: ToolShape
  tool_id: number
  radius: number | null
  diameter: number | null
  toroid_radius: number | null
  height: number
  feed: number
  flutes: number
  spindle: SpindleConfig
}

export interface ProcessDef {
  strategy: ProcessStrategy
  milling_style: MillingStyle
  overlap: number
  step_down: number
  path_pattern: PathPattern
  grid_direction: GridDirection
  spiral_direction: SpiralDirection
  rounded_corners: boolean
  radius_compensation: boolean
  trace_models: string[]
  pocketing_type: PocketingType
}

export interface BoundaryDef {
  specification: BoundsSpecification
  reference_models: string[]
  lower: Limit3D
  upper: Limit3D
  tool_boundary: ToolBoundaryMode
}

export interface Size3 {
  x: number
  y: number
  z: number
}

export interface MachineDef {
  work_area: Size3
  work_origin: AxesValues
  spindle_speed_min: number
  spindle_speed_max: number
  max_feed: number
  rapid_feed: number
  acceleration: number | null
  tool_change_time: number
  dialect: GCodeDialect
  units: LengthUnit
  description: string
}

export interface MaterialDef {
  cutting_speed: number
  chipload_factor: number
  description: string
}

export interface StockDef {
  material: string | null
  specification: BoundsSpecification
  reference_models: string[]
  lower: Limit3D
  upper: Limit3D
}

export interface TaskDef {
  type: string
  tool: string
  process: string
  bounds: string
  collision_models: string[]
  machine?: string | null
}

export interface ToolpathSource {
  type: ToolpathSourceType
  item?: string | null
  original?: string | null
}

export interface ToolpathTransformation {
  action: ToolpathTransformationAction
  offset?: PercentAxes | null
  clone_count?: number | null
  lower?: AxesValues | null
  upper?: AxesValues | null
  shift_target?: PositionShiftTarget | null
  axes?: AxesValues | null
  models?: string[]
}

export interface ToolpathDef {
  source: ToolpathSource
  transformations: ToolpathTransformation[]
}

export interface ProgramDef {
  items: string[]
  comment: string
}

export interface CornerStyleSettings {
  mode: ToolpathPathMode
  motion_tolerance: number
  naive_tolerance: number
}

export interface GCodeSettings {
  safety_height: number | null
  plunge_feedrate: number | null
  step_width: AxesValues | null
  corner_style: CornerStyleSettings | null
  unit: LengthUnit
}

export interface ExportSettingsDef {
  gcode: GCodeSettings
}

export interface ExportFormat {
  type: FormatType
  dialect: GCodeDialect
  filetype: FileType | null
  comment: string
  export_settings: string | null
}

export interface ExportTarget {
  type: string
  location: string | null
}

export interface ExportSource {
  type: "toolpath" | "model" | "program"
  items: string[]
}

export interface ExportDef {
  source: ExportSource
  format: ExportFormat
  target: ExportTarget
}

export interface ProjectDoc {
  models: Record<string, ModelDef>
  tools: Record<string, ToolDef>
  processes: Record<string, ProcessDef>
  bounds: Record<string, BoundaryDef>
  tasks: Record<string, TaskDef>
  toolpaths: Record<string, ToolpathDef>
  programs: Record<string, ProgramDef>
  export_settings: Record<string, ExportSettingsDef>
  exports: Record<string, ExportDef>
  machines: Record<string, MachineDef>
  materials: Record<string, MaterialDef>
  stock: Record<string, StockDef>
}

export type AnyCollectionItem = ProjectDoc[CollectionKey][string]

export interface ProjectRecord {
  id: string
  name: string
  revision: number
  doc: ProjectDoc
  created_at: string
  updated_at: string
}

export interface ProjectSummary {
  id: string
  name: string
  revision: number
  created_at: string
  updated_at: string
}

export interface GeometryBounds {
  min: (number | null)[]
  max: (number | null)[]
}

export type GeometryJson =
  | { kind: "trimesh"; bounds: GeometryBounds; triangles: number[][][] }
  | { kind: "polygon"; bounds: GeometryBounds; polygons: { points: number[][]; closed: boolean }[] }

export type GeometryPayload =
  | { kind: "trimesh"; bounds: GeometryBounds; positions: Float32Array }
  | {
      kind: "polygon"
      bounds: GeometryBounds
      positions: Float32Array
      offsets: Uint32Array
      closed: Uint8Array
    }

export interface BinaryMoveSet {
  actions: Uint8Array
  positions: Float32Array
}

export type ToolpathMoves = ToolpathStep[] | BinaryMoveSet

export interface AssetMeta {
  kind: "trimesh" | "polygon" | "gcode"
  bounds: GeometryBounds
  triangle_count?: number
  polygon_count?: number
  line_count?: number
  command_count?: number
  move_count?: number
  rapid_moves?: number
  cut_moves?: number
  arc_count?: number
  arc_segments?: number
  dwell_count?: number
  tool_changes?: number
  tool_count?: number
  tools?: number[]
  feedrates?: number[]
  units?: string
  source_units?: string
  cut_distance?: number
  rapid_distance?: number
  distance?: number
  duration_minutes?: number
  skipped_lines?: number
  warnings?: string[]
}

export interface Asset {
  id: string
  filename: string
  kind: string
  path: string
  size: number
  meta: AssetMeta
  created_at: string
}

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled"

export interface ToolpathStats {
  step_count: number
  move_count: number
  distance: number
  duration_minutes: number
  bounds: { min: (number | null)[]; max: (number | null)[] }
}

export interface JobResult {
  project_id: string
  toolpath?: string
  stock?: string
  export?: string
  filename?: string
  size?: number
  media_type?: string
  stats?: ToolpathStats
  verification?: SimulationVerification
  reused?: boolean
  report_id?: string
  format?: "html" | "json"
  reused_simulation?: boolean
}

export interface Job {
  id: string
  project_id: string | null
  kind: string
  status: JobStatus
  progress: number | null
  message: string | null
  result: JobResult | null
  error: string | null
  created_at: string
  updated_at: string
}

export interface ToolpathStep {
  action: number
  position?: [number, number, number]
  key?: string
  value?: unknown
  text?: string
}

export interface ToolpathResult {
  moves: ToolpathMoves
  stats: ToolpathStats
}

export interface ToolpathResultSummary {
  name: string
  stats: ToolpathStats
  created_at: string
}

export interface EngineInfo {
  version: string
  cutter_shapes: string[]
  cutter_classes: Record<string, string>
  strategies: string[]
  importers: string[]
  exporters: string[]
}

export type OperationKind = "roughing" | "finishing" | "engraving"

export interface ProjectTemplate {
  name: string
  description: string
  notes: string[]
  doc: ProjectDoc
}

export interface LibraryCustom {
  machines: string[]
  materials: string[]
  processes: string[]
  templates: string[]
}

export interface LibraryPresets {
  machines: Record<string, MachineDef>
  materials: Record<string, MaterialDef>
  processes?: Record<string, ProcessDef>
  operations: OperationKind[]
  templates: Record<string, ProjectTemplate>
  custom?: LibraryCustom
}

export interface AdvisorResult {
  tool: string
  material: string
  machine: string | null
  operation: OperationKind
  tool_params: { diameter: number; flutes: number }
  material_params: { cutting_speed: number; chipload_factor: number }
  operation_factors: { chipload: number; step_down: number }
  chip_load: number
  raw: {
    spindle_speed: number
    feed: number
    plunge_feedrate: number
    step_down: number
  }
  recommended: {
    spindle_speed: number
    feed: number
    plunge_feedrate: number
    step_down: number
  }
  limits: {
    spindle_clamped: boolean
    feed_clamped: boolean
    spindle_min: number | null
    spindle_max: number | null
    max_feed: number | null
  }
  warnings: string[]
}

export interface SimulationGrid {
  nx: number
  ny: number
  cell_size: [number, number]
  lower: [number, number]
  top_z: number
  floor_z: number
}

export interface SimulationStats {
  cells: number
  cutting_moves: number
  samples: number
  stock_volume: number
  removed_volume: number
  remaining_volume: number
  removed_percent: number
  min_z: number
  max_z: number
}

export interface MachineCheckViolation {
  axis: "x" | "y" | "z"
  side: "min" | "max"
  excess: number
}

export interface MachineCheck {
  machine: string
  fits: boolean
  work_origin: number[]
  work_area: number[]
  violations: MachineCheckViolation[]
}

export interface SimulationVerification {
  tolerance: number
  models: string[]
  skipped_models: string[]
  sample_count: number
  outside_stock_samples: number
  gouge_samples: number
  max_gouge: number
  leftover_samples: number
  max_leftover: number
  passed: boolean
  machine: MachineCheck | null
}

export interface SimulationResult {
  toolpath: string
  stock: string
  material: string | null
  bounds: { min: number[]; max: number[] }
  grid: SimulationGrid
  heights: number[] | Float32Array
  stats: SimulationStats
  verification: SimulationVerification
}

export type TimelineSegmentKind = "cut" | "rapid" | "dwell" | "tool_change"

export interface TimelineMachineParams {
  rapid_feed: number
  acceleration: number | null
  tool_change_time: number
}

export interface TimelineToolInfo {
  name: string | null
  shape: ToolShape
  radius: number
  diameter: number
  toroid_radius: number | null
  height: number
  tool_id: number
}

export interface TimelineSegment {
  kind: TimelineSegmentKind
  start: number
  end: number
  duration: number
  feedrate: number | null
  tool_id: number | null
  from: [number, number, number]
  to: [number, number, number]
}

export interface TimelineResult {
  toolpath: string
  machine: string | null
  machine_params: TimelineMachineParams
  tool: TimelineToolInfo | null
  tools: Record<string, TimelineToolInfo>
  program?: string
  items?: string[]
  safety_height: number
  safety_height_source: "derived" | "request"
  total_seconds: number
  cutting_seconds: number
  rapid_seconds: number
  dwell_seconds: number
  tool_change_seconds: number
  tool_changes: number
  distance: number
  move_count: number
  segments: TimelineSegment[]
}

export interface MachineTimelineSummary {
  machine: string
  fits: boolean
  violations: MachineCheckViolation[]
  work_origin: number[]
  work_area: number[]
  safety_height: number
  total_seconds: number
  cutting_seconds: number
  rapid_seconds: number
  dwell_seconds: number
  tool_change_seconds: number
  tool_changes: number
  distance: number
  move_count: number
}

export interface TimelineComparison {
  toolpath: string
  machines: string[]
  safety_height: number | null
  results: MachineTimelineSummary[]
}

export interface GCodeSummary {
  line_count: number
  command_count: number
  move_count: number
  rapid_moves: number
  cut_moves: number
  arc_count: number
  arc_segments: number
  dwell_count: number
  tool_changes: number
  tool_count: number
  tools: number[]
  feedrates: number[]
  units: string
  source_units: string
  cut_distance: number
  rapid_distance: number
  skipped_lines: number
  warnings: string[]
}

export interface GCodeBackplot {
  asset_id: string
  filename: string
  moves: ToolpathMoves
  stats: ToolpathStats
  summary: GCodeSummary
  timeline: TimelineResult
}