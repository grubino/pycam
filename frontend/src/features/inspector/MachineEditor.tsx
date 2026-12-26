import { useState } from "react"
import { Save } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import {
  AxisFields,
  FormSection,
  NumberField,
  SelectField,
  TextField,
} from "@/components/fields"
import { CustomPresetList, SavePresetDialog } from "@/features/PresetDialogs"
import type { MachineDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const NONE = "__none__"

const UNIT_OPTIONS = [
  { value: "metric_mm", label: "Metric (mm)" },
  { value: "imperial_inch", label: "Imperial (inch)" },
]

const DIALECT_OPTIONS = [
  { value: "linuxcnc", label: "LinuxCNC" },
  { value: "grbl", label: "GRBL" },
  { value: "marlin", label: "Marlin" },
]

export function MachineEditor({ name }: { name: string }) {
  const machine = useCamStore((state) => state.doc.machines[name])
  const library = useCamStore((state) => state.library)
  const updateItem = useCamStore((state) => state.updateItem)
  const createMachinePreset = useCamStore((state) => state.createMachinePreset)
  const [presetOpen, setPresetOpen] = useState(false)
  const [presetSaving, setPresetSaving] = useState(false)
  if (!machine) return null

  const patch = (partial: Partial<MachineDef>) => {
    updateItem("machines", name, { ...machine, ...partial })
  }
  const customPresets = library?.custom?.machines ?? []
  const customSet = new Set(customPresets)
  const presetOptions = [
    { value: NONE, label: "Load preset..." },
    ...Object.keys(library?.machines ?? {}).map((preset) => ({
      value: preset,
      label: customSet.has(preset) ? `${preset} (custom)` : preset,
    })),
  ]
  const applyPreset = (presetName: string) => {
    const preset = library?.machines[presetName]
    if (preset) {
      updateItem("machines", name, { ...preset })
    }
  }
  const handleSavePreset = async (presetName: string) => {
    if (presetSaving) return
    setPresetSaving(true)
    const saved = await createMachinePreset(presetName, machine)
    setPresetSaving(false)
    if (saved) setPresetOpen(false)
  }
  const setWorkArea = (axis: "x" | "y" | "z", value: number | null) => {
    if (value === null) return
    patch({ work_area: { ...machine.work_area, [axis]: value } })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Presets">
        <SelectField
          label="Preset library"
          value={NONE}
          options={presetOptions}
          onChange={(value) => {
            if (value !== NONE) applyPreset(value)
          }}
          description="Copies the preset values into this project machine."
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setPresetOpen(true)}
          title="Save the current machine settings as a reusable preset"
        >
          <Save data-icon="inline-start" />
          Save current as preset
        </Button>
        <CustomPresetList kind="machines" ids={customPresets} />
      </FormSection>
      {presetOpen ? (
        <SavePresetDialog
          open
          title="Save machine preset"
          description="Save this machine's envelope, motion limits and post settings to your custom preset library."
          defaultName={name}
          saving={presetSaving}
          onCancel={() => {
            if (!presetSaving) setPresetOpen(false)
          }}
          onSave={(presetName) => void handleSavePreset(presetName)}
        />
      ) : null}
      <FormSection title="Work envelope">
        <Field>
          <FieldLabel>Work area (mm)</FieldLabel>
          <div className="grid grid-cols-3 gap-2">
            <NumberField
              label="X"
              value={machine.work_area.x}
              step={10}
              onChange={(value) => setWorkArea("x", value)}
            />
            <NumberField
              label="Y"
              value={machine.work_area.y}
              step={10}
              onChange={(value) => setWorkArea("y", value)}
            />
            <NumberField
              label="Z"
              value={machine.work_area.z}
              step={10}
              onChange={(value) => setWorkArea("z", value)}
            />
          </div>
        </Field>
        <AxisFields
          label="Work origin (lower corner)"
          value={machine.work_origin ?? { x: 0, y: 0, z: 0 }}
          nullable={false}
          step={10}
          onChange={(origin) => patch({ work_origin: origin })}
        />
      </FormSection>
      <FormSection title="Motion, limits and post">
        <NumberField
          label="Minimum spindle speed (rpm)"
          value={machine.spindle_speed_min}
          step={100}
          onChange={(value) => {
            if (value !== null) patch({ spindle_speed_min: value })
          }}
        />
        <NumberField
          label="Maximum spindle speed (rpm)"
          value={machine.spindle_speed_max}
          step={100}
          onChange={(value) => {
            if (value !== null) patch({ spindle_speed_max: value })
          }}
        />
        <NumberField
          label="Maximum feed rate (mm/min)"
          value={machine.max_feed}
          step={100}
          onChange={(value) => {
            if (value !== null) patch({ max_feed: value })
          }}
        />
        <NumberField
          label="Rapid feed rate (mm/min)"
          value={machine.rapid_feed ?? 5000}
          step={100}
          onChange={(value) => {
            if (value !== null) patch({ rapid_feed: value })
          }}
        />
        <NumberField
          label="Acceleration (mm/s²)"
          value={machine.acceleration}
          step={50}
          nullable
          placeholder="constant speed"
          onChange={(value) => patch({ acceleration: value })}
        />
        <NumberField
          label="Tool change time (s)"
          value={machine.tool_change_time ?? 10}
          step={1}
          onChange={(value) => {
            if (value !== null) patch({ tool_change_time: value })
          }}
        />
        <SelectField
          label="Units"
          value={machine.units}
          options={UNIT_OPTIONS}
          onChange={(value) => patch({ units: value as MachineDef["units"] })}
        />
        <SelectField
          label="Post processor dialect"
          value={machine.dialect}
          options={DIALECT_OPTIONS}
          onChange={(value) => patch({ dialect: value as MachineDef["dialect"] })}
        />
        <TextField
          label="Description"
          value={machine.description}
          onChange={(value) => patch({ description: value })}
        />
      </FormSection>
    </div>
  )
}
