import { useState } from "react"
import { Save } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  CheckListField,
  FormSection,
  NumberField,
  SelectField,
  SwitchField,
} from "@/components/fields"
import { CustomPresetList, SavePresetDialog } from "@/features/PresetDialogs"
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

const NONE = "__none__"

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
  const library = useCamStore((state) => state.library)
  const updateItem = useCamStore((state) => state.updateItem)
  const createProcessPreset = useCamStore((state) => state.createProcessPreset)
  const [presetOpen, setPresetOpen] = useState(false)
  const [presetSaving, setPresetSaving] = useState(false)
  if (!process) return null

  const patch = (partial: Partial<ProcessDef>) => {
    updateItem("processes", name, { ...process, ...partial })
  }

  const processPresets = library?.processes ?? {}
  const customPresets = library?.custom?.processes ?? []
  const customSet = new Set(customPresets)
  const presetOptions = [
    { value: NONE, label: "Load preset..." },
    ...Object.keys(processPresets).map((preset) => ({
      value: preset,
      label: customSet.has(preset) ? `${preset} (custom)` : preset,
    })),
  ]
  const applyPreset = (presetName: string) => {
    const preset = processPresets[presetName]
    if (preset) {
      updateItem("processes", name, { ...preset })
    }
  }
  const handleSavePreset = async (presetName: string) => {
    if (presetSaving) return
    setPresetSaving(true)
    const saved = await createProcessPreset(presetName, process)
    setPresetSaving(false)
    if (saved) setPresetOpen(false)
  }

  const showPattern = process.strategy === "slice" || process.strategy === "surface"

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Presets">
        <SelectField
          label="Process presets"
          value={NONE}
          options={presetOptions}
          onChange={(value) => {
            if (value !== NONE) applyPreset(value)
          }}
          description="Copies the preset strategy and cutting parameters into this process."
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setPresetOpen(true)}
          title="Save the current process settings as a reusable preset"
        >
          <Save data-icon="inline-start" />
          Save current as preset
        </Button>
        <CustomPresetList kind="processes" ids={customPresets} />
      </FormSection>
      {presetOpen ? (
        <SavePresetDialog
          open
          title="Save process preset"
          description="Save this process's strategy, step-down, overlap and pattern settings to your custom preset library."
          defaultName={name}
          saving={presetSaving}
          onCancel={() => {
            if (!presetSaving) setPresetOpen(false)
          }}
          onSave={(presetName) => void handleSavePreset(presetName)}
        />
      ) : null}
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
