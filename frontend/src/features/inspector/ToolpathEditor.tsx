import { useEffect } from "react"
import { Eye, Loader2, Play } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FormSection, SelectField } from "@/components/fields"
import type { ToolpathDef, ToolpathSource } from "@/api/types"
import { SimulationPanel } from "@/features/inspector/SimulationPanel"
import { ToolpathTransformationsEditor } from "@/features/inspector/ToolpathTransformationsEditor"
import { useCamStore } from "@/store/camStore"

const SOURCE_TYPE_OPTIONS = [
  { value: "task", label: "Task" },
  { value: "copy", label: "Copy of toolpath" },
]

function formatDuration(minutes: number): string {
  const totalSeconds = Math.round(minutes * 60)
  if (totalSeconds < 90) {
    return `${totalSeconds}s`
  }
  return `${Math.floor(totalSeconds / 60)}m ${totalSeconds % 60}s`
}

export function ToolpathEditor({ name }: { name: string }) {
  const toolpath = useCamStore((state) => state.doc.toolpaths[name])
  const doc = useCamStore((state) => state.doc)
  const resultSummary = useCamStore((state) =>
    state.toolpathList.find((entry) => entry.name === name),
  )
  const simulation = useCamStore((state) => state.simulations[name])
  const visibleToolpath = useCamStore((state) => state.visibleToolpath)
  const jobBusy = useCamStore((state) => state.jobBusy)
  const generateToolpath = useCamStore((state) => state.generateToolpath)
  const loadToolpathResult = useCamStore((state) => state.loadToolpathResult)
  const loadStoredSimulation = useCamStore((state) => state.loadStoredSimulation)
  const updateItem = useCamStore((state) => state.updateItem)

  useEffect(() => {
    if (resultSummary && !simulation) {
      void loadStoredSimulation(name)
    }
  }, [name, resultSummary, simulation, loadStoredSimulation])

  if (!toolpath) return null

  const patch = (partial: Partial<ToolpathDef>) => {
    updateItem("toolpaths", name, { ...toolpath, ...partial })
  }
  const patchSource = (next: ToolpathSource) => patch({ source: next })
  const taskNames = Object.keys(doc.tasks)
  const otherToolpaths = Object.keys(doc.toolpaths).filter((item) => item !== name)
  const canGenerate =
    toolpath.source.type === "task"
      ? Boolean(toolpath.source.item)
      : Boolean(toolpath.source.original)

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Source">
        <SelectField
          label="Source type"
          value={toolpath.source.type}
          options={SOURCE_TYPE_OPTIONS}
          onChange={(value) => patchSource({ type: value as ToolpathSource["type"] })}
        />
        {toolpath.source.type === "task" ? (
          <SelectField
            label="Task"
            value={toolpath.source.item ?? ""}
            options={taskNames.map((item) => ({ value: item, label: item }))}
            onChange={(value) => patchSource({ type: "task", item: value })}
          />
        ) : (
          <SelectField
            label="Original toolpath"
            value={toolpath.source.original ?? ""}
            options={otherToolpaths.map((item) => ({ value: item, label: item }))}
            onChange={(value) => patchSource({ type: "copy", original: value })}
          />
        )}
      </FormSection>
      <ToolpathTransformationsEditor name={name} />
      <div className="flex flex-col gap-3">
        <Button
          onClick={() => void generateToolpath(name)}
          disabled={jobBusy || !canGenerate}
          title="Generate this toolpath"
        >
          {jobBusy ? (
            <Loader2 className="animate-spin" data-icon="inline-start" />
          ) : (
            <Play data-icon="inline-start" />
          )}
          Generate toolpath
        </Button>
        {resultSummary ? (
          <div className="flex flex-col gap-2 rounded-lg border p-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">Last result</span>
              {visibleToolpath === name ? <Badge variant="secondary">Visible</Badge> : null}
            </div>
            <p className="text-muted-foreground">
              {resultSummary.stats.move_count} moves · {resultSummary.stats.distance.toFixed(1)} mm
              · {formatDuration(resultSummary.stats.duration_minutes)}
            </p>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadToolpathResult(name)}
            >
              <Eye data-icon="inline-start" />
              Show in viewport
            </Button>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Generate to preview this toolpath in the viewport.
          </p>
        )}
      </div>
      <SimulationPanel name={name} />
    </div>
  )
}
