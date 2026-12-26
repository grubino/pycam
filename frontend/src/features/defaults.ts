import type {
  BoundaryDef,
  ExportDef,
  ExportSettingsDef,
  MachineDef,
  MaterialDef,
  ModelDef,
  ProcessDef,
  ProgramDef,
  ProjectDoc,
  StockDef,
  TaskDef,
  ToolDef,
  ToolpathDef,
} from "@/api/types"

function firstKey(record: Record<string, unknown>): string {
  return Object.keys(record)[0] ?? ""
}

export function defaultModelCopy(doc: ProjectDoc): ModelDef | null {
  const original = firstKey(doc.models)
  if (!original) {
    return null
  }
  return { source: { type: "copy", original }, transformations: [] }
}

export function defaultTool(): ToolDef {
  return {
    shape: "flat_bottom",
    tool_id: 1,
    radius: 3,
    diameter: 6,
    toroid_radius: null,
    height: 10,
    feed: 300,
    flutes: 2,
    spindle: { speed: 1000, spin_up_delay: 0, spin_up_enabled: true },
  }
}

export function defaultProcess(): ProcessDef {
  return {
    strategy: "slice",
    milling_style: "ignore",
    overlap: 0.1,
    step_down: 1,
    path_pattern: "grid",
    grid_direction: "x",
    spiral_direction: "out",
    rounded_corners: true,
    radius_compensation: false,
    trace_models: [],
    pocketing_type: "none",
  }
}

export function defaultBounds(): BoundaryDef {
  return {
    specification: "margins",
    reference_models: [],
    lower: { x: "5%", y: "5%", z: 0 },
    upper: { x: "5%", y: "5%", z: 2 },
    tool_boundary: "along",
  }
}

export function defaultTask(doc: ProjectDoc): TaskDef {
  return {
    type: "milling",
    tool: firstKey(doc.tools),
    process: firstKey(doc.processes),
    bounds: firstKey(doc.bounds),
    collision_models: Object.keys(doc.models),
    machine: firstKey(doc.machines) || null,
  }
}

export function defaultMaterial(): MaterialDef {
  return {
    cutting_speed: 250,
    chipload_factor: 0.008,
    description: "Aluminium 6061 (carbide tooling)",
  }
}

export function defaultMachine(): MachineDef {
  return {
    work_area: { x: 300, y: 200, z: 80 },
    work_origin: { x: 0, y: 0, z: 0 },
    spindle_speed_min: 10000,
    spindle_speed_max: 24000,
    max_feed: 3000,
    rapid_feed: 5000,
    acceleration: 500,
    tool_change_time: 10,
    dialect: "linuxcnc",
    units: "metric_mm",
    description: "Desktop 3-axis CNC router",
  }
}

export function defaultStock(doc: ProjectDoc): StockDef {
  return {
    material: firstKey(doc.materials) || null,
    specification: "margins",
    reference_models: [],
    lower: { x: "10%", y: "10%", z: 0 },
    upper: { x: "10%", y: "10%", z: 2 },
  }
}

export function defaultToolpath(doc: ProjectDoc): ToolpathDef {
  return {
    source: { type: "task", item: firstKey(doc.tasks) },
    transformations: [],
  }
}

export function defaultProgram(doc: ProjectDoc): ProgramDef {
  return {
    items: Object.keys(doc.toolpaths),
    comment: "",
  }
}

export function defaultExportSettings(): ExportSettingsDef {
  return {
    gcode: {
      safety_height: null,
      plunge_feedrate: null,
      step_width: null,
      corner_style: null,
      unit: "metric_mm",
    },
  }
}

export function defaultExport(doc: ProjectDoc): ExportDef {
  const firstMachine = Object.values(doc.machines)[0]
  return {
    source: { type: "toolpath", items: Object.keys(doc.toolpaths).slice(0, 1) },
    format: {
      type: "gcode",
      dialect: firstMachine?.dialect ?? "linuxcnc",
      filetype: null,
      comment: "",
      export_settings: firstKey(doc.export_settings) || null,
    },
    target: { type: "file", location: null },
  }
}
