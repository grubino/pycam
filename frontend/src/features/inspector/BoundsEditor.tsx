import {
  CheckListField,
  FormSection,
  LimitAxisFields,
  SelectField,
} from "@/components/fields"
import type { BoundaryDef, BoundsSpecification, ToolBoundaryMode } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const SPECIFICATION_OPTIONS = [
  { value: "margins", label: "Margins around model" },
  { value: "absolute", label: "Absolute coordinates" },
]

const TOOL_BOUNDARY_OPTIONS = [
  { value: "along", label: "Along boundary" },
  { value: "inside", label: "Inside boundary" },
  { value: "around", label: "Around boundary" },
]

export function BoundsEditor({ name }: { name: string }) {
  const bounds = useCamStore((state) => state.doc.bounds[name])
  const models = useCamStore((state) => state.doc.models)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!bounds) return null

  const patch = (partial: Partial<BoundaryDef>) => {
    updateItem("bounds", name, { ...bounds, ...partial })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Extent">
        <SelectField
          label="Specification"
          value={bounds.specification}
          options={SPECIFICATION_OPTIONS}
          onChange={(value) => patch({ specification: value as BoundsSpecification })}
        />
        {bounds.specification === "margins" ? (
          <CheckListField
            label="Reference models"
            options={Object.keys(models)}
            selected={bounds.reference_models}
            onChange={(next) => patch({ reference_models: next })}
            emptyText="Empty = use the task's collision models"
          />
        ) : null}
      </FormSection>
      <FormSection title="Limits">
        <LimitAxisFields
          label="Lower (value or %)"
          value={bounds.lower}
          onChange={(lower) => patch({ lower })}
        />
        <LimitAxisFields
          label="Upper (value or %)"
          value={bounds.upper}
          onChange={(upper) => patch({ upper })}
        />
      </FormSection>
      <FormSection title="Tool boundary">
        <SelectField
          label="Tool boundary"
          value={bounds.tool_boundary}
          options={TOOL_BOUNDARY_OPTIONS}
          onChange={(value) => patch({ tool_boundary: value as ToolBoundaryMode })}
          description="Inside/around offsets the X/Y limits by the tool radius"
        />
      </FormSection>
    </div>
  )
}
