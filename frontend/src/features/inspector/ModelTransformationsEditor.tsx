import { ChevronDown, ChevronUp, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { AxisFields, FormSection, NumberField, SelectField } from "@/components/fields"
import type {
  AxesValues,
  ModelScaleTarget,
  ModelTransformation,
  ModelTransformationAction,
  PositionShiftTarget,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"

const ACTION_OPTIONS = [
  { value: "scale", label: "Scale" },
  { value: "shift", label: "Shift" },
  { value: "rotate", label: "Rotate" },
  { value: "projection", label: "Project (waterline)" },
  { value: "multiply_matrix", label: "Matrix transform" },
  { value: "toggle_polygon_directions", label: "Toggle polygon directions" },
  { value: "revise_polygon_directions", label: "Revise polygon directions" },
]

const SCALE_TARGET_OPTIONS = [
  { value: "factor", label: "Factor" },
  { value: "size", label: "Target size (mm)" },
]

const SHIFT_TARGET_OPTIONS = [
  { value: "distance", label: "Distance" },
  { value: "align_min", label: "Align min" },
  { value: "align_max", label: "Align max" },
  { value: "center", label: "Center" },
]

const ACTION_LABELS: Record<ModelTransformationAction, string> = {
  scale: "Scale",
  shift: "Shift",
  rotate: "Rotate",
  projection: "Projection",
  multiply_matrix: "Matrix transform",
  toggle_polygon_directions: "Toggle polygon directions",
  revise_polygon_directions: "Revise polygon directions",
}

const ZERO_AXES: AxesValues = { x: 0, y: 0, z: 0 }
const Z_AXIS: AxesValues = { x: 0, y: 0, z: 1 }
const IDENTITY_MATRIX = [
  [1, 0, 0],
  [0, 1, 0],
  [0, 0, 1],
]

function defaultTransformation(action: ModelTransformationAction): ModelTransformation {
  switch (action) {
    case "scale":
      return { action, scale_target: "factor", axes: { x: 1, y: 1, z: 1 } }
    case "shift":
      return { action, shift_target: "distance", axes: { x: 0, y: 0, z: 0 } }
    case "rotate":
      return {
        action,
        center: { x: 0, y: 0, z: 0 },
        vector: { x: 0, y: 0, z: 1 },
        angle: 90,
      }
    case "projection":
      return { action, center: { x: 0, y: 0, z: 0 }, vector: { x: 0, y: 0, z: 1 } }
    case "multiply_matrix":
      return { action, matrix: IDENTITY_MATRIX }
    default:
      return { action }
  }
}

export function ModelTransformationsEditor({ name }: { name: string }) {
  const model = useCamStore((state) => state.doc.models[name])
  const updateItem = useCamStore((state) => state.updateItem)
  if (!model) return null

  const transformations = model.transformations
  const setTransformations = (next: ModelTransformation[]) => {
    updateItem("models", name, { ...model, transformations: next })
  }
  const updateTransformation = (index: number, next: ModelTransformation) => {
    setTransformations(transformations.map((item, itemIndex) => (itemIndex === index ? next : item)))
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
    setTransformations([...transformations, defaultTransformation(action as ModelTransformationAction)])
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
  onChange,
}: {
  transformation: ModelTransformation
  onChange: (next: ModelTransformation) => void
}) {
  const action = transformation.action

  if (action === "scale") {
    return (
      <>
        <SelectField
          label="Target"
          value={transformation.scale_target ?? "factor"}
          options={SCALE_TARGET_OPTIONS}
          onChange={(value) =>
            onChange({ ...transformation, scale_target: value as ModelScaleTarget })
          }
        />
        <AxisFields
          label="Axes factor / size"
          value={transformation.axes ?? { x: 1, y: 1, z: 1 }}
          onChange={(axes) => onChange({ ...transformation, axes })}
        />
      </>
    )
  }

  if (action === "shift") {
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

  if (action === "rotate") {
    return (
      <>
        <AxisFields
          label="Center"
          value={transformation.center ?? ZERO_AXES}
          nullable={false}
          step={1}
          onChange={(center) => onChange({ ...transformation, center })}
        />
        <AxisFields
          label="Rotation axis"
          value={transformation.vector ?? Z_AXIS}
          nullable={false}
          onChange={(vector) => onChange({ ...transformation, vector })}
        />
        <NumberField
          label="Angle (degrees)"
          value={transformation.angle ?? 90}
          step={15}
          onChange={(value) => {
            if (value !== null) onChange({ ...transformation, angle: value })
          }}
        />
      </>
    )
  }

  if (action === "projection") {
    return (
      <>
        <AxisFields
          label="Plane center"
          value={transformation.center ?? ZERO_AXES}
          nullable={false}
          step={1}
          onChange={(center) => onChange({ ...transformation, center })}
        />
        <AxisFields
          label="Plane normal"
          value={transformation.vector ?? Z_AXIS}
          nullable={false}
          onChange={(vector) => onChange({ ...transformation, vector })}
        />
      </>
    )
  }

  if (action === "multiply_matrix") {
    const matrix = transformation.matrix ?? IDENTITY_MATRIX
    const setCell = (row: number, column: number, value: number) => {
      const next = matrix.map((matrixRow, rowIndex) =>
        rowIndex === row
          ? matrixRow.map((cell, columnIndex) => (columnIndex === column ? value : cell))
          : matrixRow,
      )
      onChange({ ...transformation, matrix: next })
    }
    return (
      <>
        <p className="text-xs text-muted-foreground">3x3 transformation matrix</p>
        {matrix.map((row, rowIndex) => (
          <div key={rowIndex} className="grid grid-cols-3 gap-2">
            {row.map((cell, columnIndex) => (
              <NumberField
                key={columnIndex}
                value={cell}
                onChange={(value) => {
                  if (value !== null) setCell(rowIndex, columnIndex, value)
                }}
              />
            ))}
          </div>
        ))}
      </>
    )
  }

  return (
    <p className="text-xs text-muted-foreground">
      {action === "toggle_polygon_directions"
        ? "Reverses the winding direction of all polygons (2D models)."
        : "Automatically fixes the inside/outside winding of polygons (2D models)."}
    </p>
  )
}