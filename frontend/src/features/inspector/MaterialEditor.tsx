import { useState } from "react"
import { Save } from "lucide-react"

import { Button } from "@/components/ui/button"
import { FormSection, NumberField, SelectField, TextField } from "@/components/fields"
import { CustomPresetList, SavePresetDialog } from "@/features/PresetDialogs"
import type { MaterialDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const NONE = "__none__"

export function MaterialEditor({ name }: { name: string }) {
  const material = useCamStore((state) => state.doc.materials[name])
  const library = useCamStore((state) => state.library)
  const updateItem = useCamStore((state) => state.updateItem)
  const createMaterialPreset = useCamStore((state) => state.createMaterialPreset)
  const [presetOpen, setPresetOpen] = useState(false)
  const [presetSaving, setPresetSaving] = useState(false)
  if (!material) return null

  const patch = (partial: Partial<MaterialDef>) => {
    updateItem("materials", name, { ...material, ...partial })
  }
  const customPresets = library?.custom?.materials ?? []
  const customSet = new Set(customPresets)
  const presetOptions = [
    { value: NONE, label: "Load preset..." },
    ...Object.keys(library?.materials ?? {}).map((preset) => ({
      value: preset,
      label: customSet.has(preset) ? `${preset} (custom)` : preset,
    })),
  ]
  const applyPreset = (presetName: string) => {
    const preset = library?.materials[presetName]
    if (!preset) return
    updateItem("materials", name, {
      ...material,
      cutting_speed: preset.cutting_speed,
      chipload_factor: preset.chipload_factor,
      description: preset.description,
    })
  }
  const handleSavePreset = async (presetName: string) => {
    if (presetSaving) return
    setPresetSaving(true)
    const saved = await createMaterialPreset(presetName, material)
    setPresetSaving(false)
    if (saved) setPresetOpen(false)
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
          description="Copies the preset values into this project material."
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setPresetOpen(true)}
          title="Save the current material cutting data as a reusable preset"
        >
          <Save data-icon="inline-start" />
          Save current as preset
        </Button>
        <CustomPresetList kind="materials" ids={customPresets} />
      </FormSection>
      {presetOpen ? (
        <SavePresetDialog
          open
          title="Save material preset"
          description="Save this material's cutting speed and chip-load factor to your custom preset library."
          defaultName={name}
          saving={presetSaving}
          onCancel={() => {
            if (!presetSaving) setPresetOpen(false)
          }}
          onSave={(presetName) => void handleSavePreset(presetName)}
        />
      ) : null}
      <FormSection title="Cutting data">
        <NumberField
          label="Surface speed (m/min)"
          value={material.cutting_speed}
          step={10}
          onChange={(value) => {
            if (value !== null) patch({ cutting_speed: value })
          }}
        />
        <NumberField
          label="Chip load factor (mm/tooth per mm)"
          value={material.chipload_factor}
          step={0.001}
          onChange={(value) => {
            if (value !== null) patch({ chipload_factor: value })
          }}
        />
        <p className="text-xs text-muted-foreground">
          Spindle speed = 1000 × surface speed / (π × tool diameter). Chip load = factor × tool
          diameter × operation factor; feed = spindle speed × flutes × chip load.
        </p>
        <TextField
          label="Description"
          value={material.description}
          onChange={(value) => patch({ description: value })}
        />
      </FormSection>
    </div>
  )
}
