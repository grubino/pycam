import { Field, FieldLabel } from "@/components/ui/field"
import {
  AxisFields,
  FormSection,
  NumberField,
  SelectField,
  TextField,
} from "@/components/fields"
import type { MachineDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const NONE = "__none__"

const UNIT_OPTIONS = [
  { value: "metric_mm", label: "Metric (mm)" },
  { value: "imperial_inch", label: "Imperial (inch)" },
]

const DIALECT_OPTIONS = [{ value: "linuxcnc", label: "LinuxCNC" }]

export function MachineEditor({ name }: { name: string }) {
  const machine = useCamStore((state) => state.doc.machines[name])
  const library = useCamStore((state) => state.library)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!machine) return null

  const patch = (partial: Partial<MachineDef>) => {
    updateItem("machines", name, { ...machine, ...partial })
  }
  const presetOptions = [
    { value: NONE, label: "Load preset..." },
    ...Object.keys(library?.machines ?? {}).map((preset) => ({ value: preset, label: preset })),
  ]
  const applyPreset = (presetName: string) => {
    const preset = library?.machines[presetName]
    if (preset) {
      updateItem("machines", name, { ...preset })
    }
  }
  const setWorkArea = (axis: "x" | "y" | "z", value: number | null) => {
    if (value === null) return
    patch({ work_area: { ...machine.work_area, [axis]: value } })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Preset">
        <SelectField
          label="Built-in presets"
          value={NONE}
          options={presetOptions}
          onChange={(value) => {
            if (value !== NONE) applyPreset(value)
          }}
          description="Copies the preset values into this project machine."
        />
      </FormSection>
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
      <FormSection title="Limits and post">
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
