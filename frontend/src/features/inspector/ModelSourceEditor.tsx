import {
  AxisFields,
  CheckListField,
  FormSection,
  NumberField,
  SelectField,
  TextField,
} from "@/components/fields"
import type {
  BridgeShape,
  DistributionStrategy,
  GridSpec,
  ModelDef,
  ModelSource,
  ModelSourceType,
  SupportBridgesLayout,
} from "@/api/types"
import { useCamStore } from "@/store/camStore"

const SOURCE_TYPE_OPTIONS = [
  { value: "asset", label: "Uploaded asset" },
  { value: "copy", label: "Copy of model" },
  { value: "support_bridges", label: "Support bridges" },
  { value: "model", label: "Combine models" },
  { value: "file", label: "Local file" },
]

const LAYOUT_OPTIONS = [
  { value: "grid", label: "Grid" },
  { value: "distributed", label: "Distributed along outline" },
]

const DISTRIBUTION_OPTIONS = [
  { value: "corners", label: "Start at corners" },
  { value: "evenly", label: "Evenly spaced" },
]

const DEFAULT_GRID: GridSpec = {
  distances: { x: 10, y: 10, z: null },
  offsets: { x: [], y: [] },
}

const DEFAULT_SHAPE: BridgeShape = { height: 2, width: 1, length: 10 }

export function ModelSourceEditor({ name }: { name: string }) {
  const model = useCamStore((state) => state.doc.models[name])
  const doc = useCamStore((state) => state.doc)
  const assets = useCamStore((state) => state.assets)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!model) return null

  const source = model.source
  const patch = (partial: Partial<ModelDef>) => updateItem("models", name, { ...model, ...partial })
  const patchSource = (next: ModelSource) => patch({ source: next })
  const otherModelNames = Object.keys(doc.models).filter((item) => item !== name)
  const asset =
    source.type === "asset" ? assets.find((item) => item.id === source.asset_id) : undefined
  const shape = source.shape ?? DEFAULT_SHAPE
  const patchShape = (partial: Partial<BridgeShape>) =>
    patchSource({ ...source, shape: { ...shape, ...partial } })
  const grid = source.grid ?? DEFAULT_GRID

  return (
    <FormSection title="Source">
      <SelectField
        label="Source type"
        value={source.type}
        options={SOURCE_TYPE_OPTIONS}
        onChange={(value) => patchSource({ type: value as ModelSourceType })}
      />
      {source.type === "asset" ? (
        <p className="text-xs text-muted-foreground">
          {asset
            ? `Asset: ${asset.filename} (${asset.meta.kind})`
            : "Asset not found - upload the model file again."}
        </p>
      ) : null}
      {source.type === "copy" ? (
        <SelectField
          label="Original model"
          value={source.original ?? ""}
          options={otherModelNames.map((item) => ({ value: item, label: item }))}
          onChange={(value) => patchSource({ type: "copy", original: value })}
        />
      ) : null}
      {source.type === "file" ? (
        <TextField
          label="File location"
          value={source.location ?? ""}
          placeholder="/path/to/model.stl"
          onChange={(value) => patchSource({ type: "file", location: value })}
        />
      ) : null}
      {source.type === "model" ? (
        <CheckListField
          label="Models to combine"
          options={otherModelNames}
          selected={source.items ?? []}
          onChange={(items) => patchSource({ ...source, items })}
        />
      ) : null}
      {source.type === "support_bridges" ? (
        <>
          <CheckListField
            label="Reference models"
            options={otherModelNames}
            selected={source.models ?? []}
            onChange={(models) => patchSource({ ...source, models })}
          />
          <SelectField
            label="Layout"
            value={source.layout ?? "grid"}
            options={LAYOUT_OPTIONS}
            onChange={(value) =>
              patchSource({ ...source, layout: value as SupportBridgesLayout })
            }
          />
          {(source.layout ?? "grid") === "grid" ? (
            <AxisFields
              label="Grid distances (X/Y)"
              value={grid.distances}
              nullable={false}
              step={1}
              onChange={(distances) => patchSource({ ...source, grid: { ...grid, distances } })}
            />
          ) : (
            <>
              <SelectField
                label="Distribution"
                value={source.distribution ?? "corners"}
                options={DISTRIBUTION_OPTIONS}
                onChange={(value) =>
                  patchSource({
                    ...source,
                    distribution: value as DistributionStrategy,
                  })
                }
              />
              <NumberField
                label="Minimum count"
                value={source.minimum_count ?? 3}
                step={1}
                onChange={(value) => {
                  if (value !== null) {
                    patchSource({ ...source, minimum_count: Math.round(value) })
                  }
                }}
              />
              <NumberField
                label="Average distance (mm)"
                value={source.average_distance ?? null}
                step={1}
                nullable
                onChange={(value) => patchSource({ ...source, average_distance: value })}
              />
            </>
          )}
          <NumberField
            label="Bridge height (mm)"
            value={shape.height}
            step={0.5}
            onChange={(value) => {
              if (value !== null) patchShape({ height: value })
            }}
          />
          <NumberField
            label="Bridge width (mm)"
            value={shape.width}
            step={0.5}
            onChange={(value) => {
              if (value !== null) patchShape({ width: value })
            }}
          />
          <NumberField
            label="Bridge length (mm)"
            value={shape.length}
            step={1}
            onChange={(value) => {
              if (value !== null) patchShape({ length: value })
            }}
          />
        </>
      ) : null}
      <p className="text-xs text-muted-foreground">
        Save the project to refresh the 3D preview after changing the source or transformations.
      </p>
    </FormSection>
  )
}
