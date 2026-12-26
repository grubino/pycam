import {
  AxisFields,
  FormSection,
  NumberField,
  SelectField,
  SwitchField,
} from "@/components/fields"
import type {
  CornerStyleSettings,
  GCodeSettings,
  ToolpathPathMode,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"

const UNIT_OPTIONS = [
  { value: "metric_mm", label: "Metric (mm)" },
  { value: "imperial_inch", label: "Imperial (inch)" },
]

const CORNER_MODE_OPTIONS = [
  { value: "exact_path", label: "Exact path (G61)" },
  { value: "exact stop", label: "Exact stop (G61.1)" },
  { value: "optimize_speed", label: "Optimize speed (G64)" },
  { value: "optimize_tolerance", label: "Optimize tolerance (G64 P...)" },
]

export function ExportSettingsEditor({ name }: { name: string }) {
  const settings = useCamStore((state) => state.doc.export_settings[name])
  const updateItem = useCamStore((state) => state.updateItem)
  if (!settings) return null

  const gcode = settings.gcode
  const patchGcode = (partial: Partial<GCodeSettings>) => {
    updateItem("export_settings", name, { ...settings, gcode: { ...gcode, ...partial } })
  }
  const patchCorner = (partial: Partial<CornerStyleSettings>) => {
    if (!gcode.corner_style) return
    patchGcode({ corner_style: { ...gcode.corner_style, ...partial } })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="GCode">
        <SelectField
          label="Unit"
          value={gcode.unit}
          options={UNIT_OPTIONS}
          onChange={(value) => patchGcode({ unit: value as GCodeSettings["unit"] })}
        />
        <NumberField
          label="Safety height (mm)"
          value={gcode.safety_height}
          step={1}
          nullable
          onChange={(value) => patchGcode({ safety_height: value })}
        />
        <NumberField
          label="Plunge feedrate limit (mm/min)"
          value={gcode.plunge_feedrate}
          step={5}
          nullable
          onChange={(value) => patchGcode({ plunge_feedrate: value })}
        />
      </FormSection>
      <FormSection title="Step width">
        <SwitchField
          label="Limit step width"
          checked={gcode.step_width !== null}
          onChange={(checked) =>
            patchGcode({ step_width: checked ? { x: 0.1, y: 0.1, z: 0.1 } : null })
          }
        />
        {gcode.step_width !== null ? (
          <AxisFields
            label="Step width X/Y/Z (mm)"
            value={gcode.step_width}
            nullable={false}
            step={0.05}
            onChange={(value) => patchGcode({ step_width: value })}
          />
        ) : null}
      </FormSection>
      <FormSection title="Corner style">
        <SwitchField
          label="Enable corner style"
          checked={gcode.corner_style !== null}
          onChange={(checked) =>
            patchGcode({
              corner_style: checked
                ? { mode: "optimize_tolerance", motion_tolerance: 0.05, naive_tolerance: 0 }
                : null,
            })
          }
        />
        {gcode.corner_style !== null ? (
          <>
            <SelectField
              label="Mode"
              value={gcode.corner_style.mode}
              options={CORNER_MODE_OPTIONS}
              onChange={(value) => patchCorner({ mode: value as ToolpathPathMode })}
            />
            <NumberField
              label="Motion tolerance (mm)"
              value={gcode.corner_style.motion_tolerance}
              step={0.01}
              onChange={(value) => {
                if (value !== null) patchCorner({ motion_tolerance: value })
              }}
            />
            <NumberField
              label="Naive tolerance (mm)"
              value={gcode.corner_style.naive_tolerance}
              step={0.01}
              onChange={(value) => {
                if (value !== null) patchCorner({ naive_tolerance: value })
              }}
            />
          </>
        ) : null}
      </FormSection>
    </div>
  )
}
