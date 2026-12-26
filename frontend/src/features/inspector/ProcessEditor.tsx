import {
  CheckListField,
  FormSection,
  NumberField,
  SelectField,
  SwitchField,
} from "@/components/fields"
import type {
  GridDirection,
  MillingStyle,
  PathPattern,
  PocketingType,
  ProcessDef,
  ProcessStrategy,
  SpiralDirection,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"

const STRATEGY_OPTIONS = [
  { value: "slice", label: "Slice removal (Push Cutter)" },
  { value: "contour", label: "Contour / waterline" },
  { value: "surface", label: "Surfacing (Drop Cutter)" },
  { value: "engrave", label: "Engraving" },
]

const MILLING_OPTIONS = [
  { value: "ignore", label: "Ignore (zigzag)" },
  { value: "conventional", label: "Conventional / up" },
  { value: "climb", label: "Climb / down" },
]

const PATH_PATTERN_OPTIONS = [
  { value: "grid", label: "Grid (zigzag)" },
  { value: "spiral", label: "Spiral" },
]

const GRID_DIRECTION_OPTIONS = [
  { value: "x", label: "X" },
  { value: "y", label: "Y" },
  { value: "xy", label: "XY" },
]

const SPIRAL_DIRECTION_OPTIONS = [
  { value: "out", label: "Inside -> outside" },
  { value: "in", label: "Outside -> inside" },
]

const POCKETING_OPTIONS = [
  { value: "none", label: "None" },
  { value: "holes", label: "Holes (inward)" },
  { value: "material", label: "Material (outward)" },
]

export function ProcessEditor({ name }: { name: string }) {
  const process = useCamStore((state) => state.doc.processes[name])
  const models = useCamStore((state) => state.doc.models)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!process) return null

  const patch = (partial: Partial<ProcessDef>) => {
    updateItem("processes", name, { ...process, ...partial })
  }

  const showPattern = process.strategy === "slice" || process.strategy === "surface"

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Strategy">
        <SelectField
          label="Strategy"
          value={process.strategy}
          options={STRATEGY_OPTIONS}
          onChange={(value) => patch({ strategy: value as ProcessStrategy })}
        />
        <NumberField
          label="Step down (mm)"
          value={process.step_down}
          step={0.25}
          onChange={(value) => {
            if (value !== null) patch({ step_down: value })
          }}
        />
        {process.strategy !== "engrave" ? (
          <NumberField
            label="Overlap"
            value={process.overlap}
            step={0.05}
            onChange={(value) => {
              if (value !== null) patch({ overlap: Math.min(0.95, Math.max(0, value)) })
            }}
          />
        ) : null}
        <SelectField
          label="Milling style"
          value={process.milling_style}
          options={MILLING_OPTIONS}
          onChange={(value) => patch({ milling_style: value as MillingStyle })}
        />
      </FormSection>
      {showPattern ? (
        <FormSection title="Pattern">
          <SelectField
            label="Path pattern"
            value={process.path_pattern}
            options={PATH_PATTERN_OPTIONS}
            onChange={(value) => patch({ path_pattern: value as PathPattern })}
          />
          {process.path_pattern === "grid" ? (
            <SelectField
              label="Grid direction"
              value={process.grid_direction}
              options={GRID_DIRECTION_OPTIONS}
              onChange={(value) => patch({ grid_direction: value as GridDirection })}
            />
          ) : (
            <>
              <SelectField
                label="Spiral direction"
                value={process.spiral_direction}
                options={SPIRAL_DIRECTION_OPTIONS}
                onChange={(value) => patch({ spiral_direction: value as SpiralDirection })}
              />
              <SwitchField
                label="Rounded corners"
                checked={process.rounded_corners}
                onChange={(checked) => patch({ rounded_corners: checked })}
              />
            </>
          )}
        </FormSection>
      ) : null}
      {process.strategy === "engrave" ? (
        <FormSection title="Engraving">
          <CheckListField
            label="Trace models"
            options={Object.keys(models)}
            selected={process.trace_models}
            onChange={(next) => patch({ trace_models: next })}
            emptyText="Import a 2D model (SVG/DXF) to trace"
          />
          <SwitchField
            label="Radius compensation"
            checked={process.radius_compensation}
            onChange={(checked) => patch({ radius_compensation: checked })}
          />
          <SelectField
            label="Pocketing"
            value={process.pocketing_type}
            options={POCKETING_OPTIONS}
            onChange={(value) => patch({ pocketing_type: value as PocketingType })}
          />
        </FormSection>
      ) : null}
    </div>
  )
}
