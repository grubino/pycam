import { ChevronDown, ChevronUp, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  AxisFields,
  CheckListField,
  FormSection,
  NumberField,
  PercentAxisFields,
  SelectField,
} from "@/components/fields"
import type {
  AxesValues,
  PositionShiftTarget,
  ToolpathTransformation,
  ToolpathTransformationAction,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"

const ACTION_OPTIONS = [
  { value: "clone", label: "Clone (array copy)" },
  { value: "shift", label: "Shift" },
  { value: "crop", label: "Crop to models" },
]

const SHIFT_TARGET_OPTIONS = [
  { value: "distance", label: "Distance" },
  { value: "align_min", label: "Align min" },
  { value: "align_max", label: "Align max" },
  { value: "center", label: "Center" },
]

const ACTION_LABELS: Record<ToolpathTransformationAction, string> = {
  clone: "Clone",
  shift: "Shift",
  crop: "Crop",
}

const ZERO_AXES: AxesValues = { x: 0, y: 0, z: 0 }

function defaultTransformation(action: ToolpathTransformationAction): ToolpathTransformation {
  switch (action) {
    case "clone":
      return { action, offset: { x: 0, y: 0, z: 0 }, clone_count: 1 }
    case "shift":
      return { action, shift_target: "distance", axes: { x: 0, y: 0, z: 0 } }
    case "crop":
      return { action, models: [] }
  }
}

export function ToolpathTransformationsEditor({ name }: { name: string }) {
  const toolpath = useCamStore((state) => state.doc.toolpaths[name])
  const models = useCamStore((state) => state.doc.models)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!toolpath) return null

  const modelNames = Object.keys(models)

  const transformations = toolpath.transformations
  const setTransformations = (next: ToolpathTransformation[]) => {
    updateItem("toolpaths", name, { ...toolpath, transformations: next })
  }
  const updateTransformation = (index: number, next: ToolpathTransformation) => {
    setTransformations(
      transformations.map((item, itemIndex) => (itemIndex === index ? next : item)),
    )
  }
  const removeTransformation = (index: number) => {
    setTransformations(transformations.filter((_, itemIndex) => itemIndex !== index))
  }
  const moveTransformation = (index: number, offset: number) => {
    const target = index + offset
    if (target < 0 || target >= transformations.length) return
    const next = [...transformations]
    const [item] = next.splice(index, 1)
    next.splice(target, 0, item)
    setTransformations(next)
  }
  const addTransformation = (action: string) => {
    setTransformations([
      ...transformations,
      defaultTransformation(action as ToolpathTransformationAction),
    ])
  }

  return (
    <FormSection title="Transformations">
      {transformations.length === 0 ? (
        <p className="text-xs text-muted-foreground">No transformations.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {transformations.map((transformation, index) => (
            <div key={index} className="flex flex-col gap-3 rounded-lg border p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium">
                  {ACTION_LABELS[transformation.action]}
                </span>
                <div className="flex items-center gap-0.5">
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    disabled={index === 0}
                    onClick={() => moveTransformation(index, -1)}
                    title="Move up"
                    aria-label="Move transformation up"
                  >
                    <ChevronUp />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    disabled={index === transformations.length - 1}
                    onClick={() => moveTransformation(index, 1)}
                    title="Move down"
                    aria-label="Move transformation down"
                  >
                    <ChevronDown />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    onClick={() => removeTransformation(index)}
                    title="Remove transformation"
                    aria-label="Remove transformation"
                  >
                    <X />
                  </Button>
                </div>
              </div>
              <TransformationFields
                transformation={transformation}
                modelNames={modelNames}
                onChange={(next) => updateTransformation(index, next)}
              />
            </div>
          ))}
        </div>
      )}
      <SelectField
        label="Add transformation"
        value=""
        options={ACTION_OPTIONS}
        onChange={addTransformation}
      />
    </FormSection>
  )
}

function TransformationFields({
  transformation,
  modelNames,
  onChange,
}: {
  transformation: ToolpathTransformation
  modelNames: string[]
  onChange: (next: ToolpathTransformation) => void
}) {
  if (transformation.action === "clone") {
    return (
      <>
        <PercentAxisFields
          label="Offset (mm or %)"
          value={transformation.offset ?? { x: 0, y: 0, z: 0 }}
          onChange={(offset) => onChange({ ...transformation, offset })}
        />
        <NumberField
          label="Clone count"
          value={transformation.clone_count ?? 1}
          step={1}
          onChange={(value) => {
            if (value !== null) {
              onChange({ ...transformation, clone_count: Math.max(1, Math.round(value)) })
            }
          }}
        />
        <p className="text-xs text-muted-foreground">
          Offsets may be percentages of the toolpath size, e.g. 110%.
        </p>
      </>
    )
  }
  if (transformation.action === "shift") {
    return (
      <>
        <SelectField
          label="Shift target"
          value={transformation.shift_target ?? "distance"}
          options={SHIFT_TARGET_OPTIONS}
          onChange={(value) =>
            onChange({ ...transformation, shift_target: value as PositionShiftTarget })
          }
        />
        <AxisFields
          label="Axes"
          value={transformation.axes ?? ZERO_AXES}
          onChange={(axes) => onChange({ ...transformation, axes })}
        />
      </>
    )
  }
  return (
    <CheckListField
      label="Crop to 2D models"
      options={modelNames}
      selected={transformation.models ?? []}
      onChange={(models) => onChange({ ...transformation, models })}
      emptyText="Import a 2D model (SVG/DXF) to crop against"
    />
  )
}