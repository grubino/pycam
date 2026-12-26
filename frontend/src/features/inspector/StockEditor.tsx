import {
  CheckListField,
  FormSection,
  LimitAxisFields,
  SelectField,
} from "@/components/fields"
import type { BoundsSpecification, StockDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const NONE = "__none__"

const SPECIFICATION_OPTIONS = [
  { value: "margins", label: "Margins around model" },
  { value: "absolute", label: "Absolute coordinates" },
]

export function StockEditor({ name }: { name: string }) {
  const stock = useCamStore((state) => state.doc.stock[name])
  const doc = useCamStore((state) => state.doc)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!stock) return null

  const patch = (partial: Partial<StockDef>) => {
    updateItem("stock", name, { ...stock, ...partial })
  }
  const materialOptions = [
    { value: NONE, label: "No material" },
    ...Object.keys(doc.materials).map((item) => ({ value: item, label: item })),
  ]

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Workpiece">
        <SelectField
          label="Material"
          value={stock.material ?? NONE}
          options={materialOptions}
          onChange={(value) => patch({ material: value === NONE ? null : value })}
          description="Material label for the stock; feeds & speeds are advised in the tool editor."
        />
        <SelectField
          label="Box specification"
          value={stock.specification}
          options={SPECIFICATION_OPTIONS}
          onChange={(value) => patch({ specification: value as BoundsSpecification })}
        />
        {stock.specification === "margins" ? (
          <CheckListField
            label="Reference models"
            options={Object.keys(doc.models)}
            selected={stock.reference_models}
            onChange={(next) => patch({ reference_models: next })}
            emptyText="Empty = all project models"
          />
        ) : null}
      </FormSection>
      <FormSection title="Stock limits">
        <LimitAxisFields
          label={
            stock.specification === "margins"
              ? "Lower margins (value or %)"
              : "Lower corner (absolute)"
          }
          value={stock.lower}
          onChange={(lower) => patch({ lower })}
        />
        <LimitAxisFields
          label={
            stock.specification === "margins"
              ? "Upper margins (value or %)"
              : "Upper corner (absolute)"
          }
          value={stock.upper}
          onChange={(upper) => patch({ upper })}
        />
        <p className="text-xs text-muted-foreground">
          The stock box is the initial material for the heightmap simulation.
        </p>
      </FormSection>
    </div>
  )
}
