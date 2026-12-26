import { Download, Loader2, Play } from "lucide-react"

import { buttonVariants, Button } from "@/components/ui/button"
import { CheckListField, FormSection, SelectField, TextField } from "@/components/fields"
import type { ExportDef, ExportFormat, ExportSource, FormatType } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const SOURCE_TYPE_OPTIONS = [
  { value: "toolpath", label: "Toolpath(s)" },
  { value: "program", label: "Program(s)" },
  { value: "model", label: "Model(s)" },
]

const FORMAT_TYPE_OPTIONS = [
  { value: "gcode", label: "GCode" },
  { value: "model", label: "Model" },
]

const DIALECT_OPTIONS = [
  { value: "linuxcnc", label: "LinuxCNC" },
  { value: "grbl", label: "GRBL" },
  { value: "marlin", label: "Marlin" },
]
const FILETYPE_OPTIONS = [{ value: "stl", label: "STL" }]
const NONE_VALUE = "__none__"

export function ExportEditor({ name }: { name: string }) {
  const exportDef = useCamStore((state) => state.doc.exports[name])
  const doc = useCamStore((state) => state.doc)
  const projectId = useCamStore((state) => state.projectId)
  const exportResult = useCamStore((state) => state.exportResults[name])
  const jobBusy = useCamStore((state) => state.jobBusy)
  const runExport = useCamStore((state) => state.runExport)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!exportDef) return null

  const patch = (partial: Partial<ExportDef>) => {
    updateItem("exports", name, { ...exportDef, ...partial })
  }
  const patchSource = (partial: Partial<ExportSource>) => {
    patch({ source: { ...exportDef.source, ...partial } })
  }
  const patchFormat = (partial: Partial<ExportFormat>) => {
    patch({ format: { ...exportDef.format, ...partial } })
  }

  const setFormatType = (value: string) => {
    const type = value as FormatType
    if (type === "model") {
      patchFormat({ type, filetype: "stl" })
    } else {
      const firstMachine = Object.values(doc.machines)[0]
      patchFormat({ type, dialect: firstMachine?.dialect ?? "linuxcnc" })
    }
  }

  const availableItems =
    exportDef.source.type === "toolpath"
      ? Object.keys(doc.toolpaths)
      : exportDef.source.type === "program"
        ? Object.keys(doc.programs)
        : Object.keys(doc.models)
  const settingsOptions = [
    { value: NONE_VALUE, label: "None" },
    ...Object.keys(doc.export_settings).map((item) => ({ value: item, label: item })),
  ]
  const downloadUrl = projectId
    ? `/api/projects/${projectId}/exports/${encodeURIComponent(name)}/download`
    : null

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Source">
        <SelectField
          label="Source type"
          value={exportDef.source.type}
          options={SOURCE_TYPE_OPTIONS}
          onChange={(value) =>
            patchSource({ type: value as ExportSource["type"], items: [] })
          }
        />
        <CheckListField
          label={
            exportDef.source.type === "toolpath"
              ? "Toolpaths"
              : exportDef.source.type === "program"
                ? "Programs"
                : "Models"
          }
          options={availableItems}
          selected={exportDef.source.items}
          onChange={(items) => patchSource({ items })}
          emptyText={
            exportDef.source.type === "toolpath"
              ? "Create a toolpath first"
              : exportDef.source.type === "program"
                ? "Create a program first"
                : "Import a model first"
          }
        />
      </FormSection>
      <FormSection title="Format">
        <SelectField
          label="Format"
          value={exportDef.format.type}
          options={FORMAT_TYPE_OPTIONS}
          onChange={setFormatType}
        />
        {exportDef.format.type === "gcode" ? (
          <>
            <SelectField
              label="Dialect"
              value={exportDef.format.dialect}
              options={DIALECT_OPTIONS}
              onChange={(value) => patchFormat({ dialect: value as ExportFormat["dialect"] })}
            />
            <TextField
              label="Comment"
              value={exportDef.format.comment}
              placeholder="Header comment (optional)"
              onChange={(value) => patchFormat({ comment: value })}
            />
            <SelectField
              label="Export settings"
              value={exportDef.format.export_settings ?? NONE_VALUE}
              options={settingsOptions}
              onChange={(value) =>
                patchFormat({ export_settings: value === NONE_VALUE ? null : value })
              }
            />
          </>
        ) : (
          <SelectField
            label="File type"
            value={exportDef.format.filetype ?? "stl"}
            options={FILETYPE_OPTIONS}
            onChange={(value) => patchFormat({ filetype: value as ExportFormat["filetype"] })}
          />
        )}
      </FormSection>
      <div className="flex flex-col gap-3">
        <Button
          onClick={() => void runExport(name)}
          disabled={jobBusy || exportDef.source.items.length === 0}
          title="Run export"
        >
          {jobBusy ? (
            <Loader2 className="animate-spin" data-icon="inline-start" />
          ) : (
            <Play data-icon="inline-start" />
          )}
          Run export
        </Button>
        {exportResult && downloadUrl ? (
          <a
            href={downloadUrl}
            download={exportResult.filename}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <Download className="size-3.5" />
            Download {exportResult.filename}
          </a>
        ) : null}
        {exportResult ? (
          <p className="text-xs text-muted-foreground">
            Generated {exportResult.filename} ({exportResult.size} bytes)
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">
            Run the export to generate a downloadable file.
          </p>
        )}
      </div>
    </div>
  )
}
