import { FormSection, NumberField, SelectField, SwitchField } from "@/components/fields"
import type { ToolDef, ToolShape } from "@/api/types"
import { FeedsSpeedsAdvisor } from "@/features/inspector/FeedsSpeedsAdvisor"
import { useCamStore } from "@/store/camStore"

const SHAPE_OPTIONS = [
  { value: "flat_bottom", label: "Flat bottom (cylindrical)" },
  { value: "ball_nose", label: "Ball nose (spherical)" },
  { value: "torus", label: "Bull nose (toroidal)" },
]

export function ToolEditor({ name }: { name: string }) {
  const tool = useCamStore((state) => state.doc.tools[name])
  const updateItem = useCamStore((state) => state.updateItem)
  if (!tool) return null

  const patch = (partial: Partial<ToolDef>) => {
    updateItem("tools", name, { ...tool, ...partial })
  }

  const setShape = (shape: string) => {
    const nextShape = shape as ToolShape
    patch({
      shape: nextShape,
      toroid_radius: nextShape === "torus" ? (tool.toroid_radius ?? 1) : tool.toroid_radius,
    })
  }

  const setSpindle = (partial: Partial<ToolDef["spindle"]>) => {
    patch({ spindle: { ...tool.spindle, ...partial } })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Geometry">
        <SelectField label="Shape" value={tool.shape} options={SHAPE_OPTIONS} onChange={setShape} />
        <NumberField
          label="Diameter (mm)"
          value={tool.diameter}
          step={0.5}
          onChange={(value) => {
            if (value !== null) patch({ diameter: value, radius: value / 2 })
          }}
        />
        <NumberField
          label="Radius (mm)"
          value={tool.radius}
          step={0.25}
          onChange={(value) => {
            if (value !== null) patch({ radius: value, diameter: value * 2 })
          }}
        />
        {tool.shape === "torus" ? (
          <NumberField
            label="Corner radius (mm)"
            value={tool.toroid_radius}
            step={0.25}
            onChange={(value) => {
              if (value !== null) patch({ toroid_radius: value })
            }}
          />
        ) : null}
        <NumberField
          label="Height (mm)"
          value={tool.height}
          step={1}
          onChange={(value) => {
            if (value !== null) patch({ height: value })
          }}
        />
      </FormSection>
      <FormSection title="Cutting">
        <NumberField
          label="Feed rate (mm/min)"
          value={tool.feed}
          step={10}
          onChange={(value) => {
            if (value !== null) patch({ feed: value })
          }}
        />
        <NumberField
          label="Tool ID"
          value={tool.tool_id}
          step={1}
          onChange={(value) => {
            if (value !== null) patch({ tool_id: Math.round(value) })
          }}
        />
        <NumberField
          label="Flutes"
          value={tool.flutes ?? 2}
          step={1}
          onChange={(value) => {
            if (value !== null) patch({ flutes: Math.max(1, Math.round(value)) })
          }}
        />
      </FormSection>
      <FormSection title="Spindle">
        <NumberField
          label="Spindle speed (rpm)"
          value={tool.spindle.speed}
          step={100}
          onChange={(value) => {
            if (value !== null) setSpindle({ speed: value })
          }}
        />
        <SwitchField
          label="Spin up before cutting"
          checked={tool.spindle.spin_up_enabled}
          onChange={(checked) => setSpindle({ spin_up_enabled: checked })}
        />
        {tool.spindle.spin_up_enabled ? (
          <NumberField
            label="Spin up delay (s)"
            value={tool.spindle.spin_up_delay}
            step={0.5}
            onChange={(value) => {
              if (value !== null) setSpindle({ spin_up_delay: value })
            }}
          />
        ) : null}
      </FormSection>
      <FeedsSpeedsAdvisor name={name} />
    </div>
  )
}
