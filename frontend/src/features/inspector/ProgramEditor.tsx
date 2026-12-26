import { useState } from "react"
import { ChevronDown, ChevronUp, Loader2, Play, X } from "lucide-react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FormSection, SelectField, TextField } from "@/components/fields"
import { apiPost, errorMessage } from "@/api/client"
import type { ProgramDef, ProjectDoc, TimelineResult, ToolpathDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const NONE = "__none__"
const AUTO_MACHINE = "__auto__"

function toolForToolpath(doc: ProjectDoc, name: string): string | null {
  const seen = new Set<string>()
  let current: string | undefined = name
  while (current && !seen.has(current)) {
    seen.add(current)
    const definition: ToolpathDef | undefined = doc.toolpaths[current]
    if (!definition) return null
    if (definition.source.type === "task") {
      const task = definition.source.item ? doc.tasks[definition.source.item] : undefined
      return task?.tool ?? null
    }
    current = definition.source.original ?? undefined
  }
  return null
}

export function ProgramEditor({ name }: { name: string }) {
  const program = useCamStore((state) => state.doc.programs[name])
  const doc = useCamStore((state) => state.doc)
  const projectId = useCamStore((state) => state.projectId)
  const dirty = useCamStore((state) => state.dirty)
  const saveProject = useCamStore((state) => state.saveProject)
  const updateItem = useCamStore((state) => state.updateItem)
  const [machineName, setMachineName] = useState("")
  const [timeline, setTimeline] = useState<TimelineResult | null>(null)
  const [loading, setLoading] = useState(false)
  if (!program) return null

  const patch = (partial: Partial<ProgramDef>) => {
    updateItem("programs", name, { ...program, ...partial })
  }
  const toolpathNames = Object.keys(doc.toolpaths)
  const available = toolpathNames.filter((item) => !program.items.includes(item))
  const addOptions = [
    { value: NONE, label: "Add toolpath..." },
    ...available.map((item) => ({ value: item, label: item })),
  ]
  const machineNames = Object.keys(doc.machines)
  const effectiveMachine = doc.machines[machineName] ? machineName : ""

  const addToolpath = (value: string) => {
    if (value === NONE) return
    patch({ items: [...program.items, value] })
    setTimeline(null)
  }
  const moveItem = (index: number, direction: -1 | 1) => {
    const target = index + direction
    if (target < 0 || target >= program.items.length) return
    const items = [...program.items]
    const [item] = items.splice(index, 1)
    items.splice(target, 0, item)
    patch({ items })
    setTimeline(null)
  }
  const removeItem = (index: number) => {
    patch({ items: program.items.filter((_, current) => current !== index) })
    setTimeline(null)
  }

  const calculateTiming = async () => {
    if (!projectId || program.items.length === 0) return
    if (dirty) {
      const saved = await saveProject({ silent: true })
      if (!saved) return
    }
    setLoading(true)
    try {
      const result = await apiPost<TimelineResult>(
        `/projects/${projectId}/programs/${encodeURIComponent(name)}/timeline`,
        { machine: effectiveMachine || null },
      )
      setTimeline(result)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Program">
        <TextField
          label="Comment"
          value={program.comment}
          placeholder="Program header comment (optional)"
          onChange={(value) => patch({ comment: value })}
        />
        {program.items.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            Add toolpaths below to build a multi-tool program.
          </p>
        ) : (
          <div className="flex flex-col gap-1">
            {program.items.map((item, index) => {
              const toolName = toolForToolpath(doc, item)
              return (
                <div
                  key={`${item}-${index}`}
                  className="flex items-center gap-1.5 rounded-md border px-2 py-1.5 text-xs"
                >
                  <span className="w-4 text-right text-muted-foreground">{index + 1}</span>
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate font-medium">{item}</span>
                    <span className="truncate text-[10px] text-muted-foreground">
                      {toolName ?? "unknown tool"}
                    </span>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    disabled={index === 0}
                    onClick={() => moveItem(index, -1)}
                    title={`Move ${item} up`}
                    aria-label={`Move ${item} up`}
                  >
                    <ChevronUp />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    disabled={index === program.items.length - 1}
                    onClick={() => moveItem(index, 1)}
                    title={`Move ${item} down`}
                    aria-label={`Move ${item} down`}
                  >
                    <ChevronDown />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    onClick={() => removeItem(index)}
                    title={`Remove ${item}`}
                    aria-label={`Remove ${item}`}
                  >
                    <X />
                  </Button>
                </div>
              )
            })}
          </div>
        )}
        <SelectField
          label="Add toolpath"
          value={NONE}
          options={addOptions}
          onChange={addToolpath}
          description={
            program.items.length === toolpathNames.length && toolpathNames.length > 0
              ? "All toolpaths are already in this program."
              : "Toolpaths run in this order with a tool change between them."
          }
        />
      </FormSection>
      <FormSection title="Timeline & tools">
        <SelectField
          label="Timeline machine"
          value={effectiveMachine || AUTO_MACHINE}
          options={[
            { value: AUTO_MACHINE, label: "Auto (first task machine)" },
            ...machineNames.map((item) => ({ value: item, label: item })),
          ]}
          onChange={(value) => {
            setMachineName(value === AUTO_MACHINE ? "" : value)
            setTimeline(null)
          }}
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => void calculateTiming()}
          disabled={loading || program.items.length === 0 || !projectId}
          title="Estimate timing and tool changes for this program"
        >
          {loading ? (
            <Loader2 className="animate-spin" data-icon="inline-start" />
          ) : (
            <Play data-icon="inline-start" />
          )}
          Calculate timing
        </Button>
        {timeline ? (
          <div className="flex flex-col gap-2 rounded-lg border p-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">
                Estimated {timeline.total_seconds.toFixed(1)} s
              </span>
              <Badge variant="secondary">{timeline.machine ?? "default"}</Badge>
            </div>
            <p className="text-muted-foreground">
              Cutting {timeline.cutting_seconds.toFixed(1)} s · rapid{" "}
              {timeline.rapid_seconds.toFixed(1)} s · tool changes{" "}
              {timeline.tool_change_seconds.toFixed(1)} s ({timeline.tool_changes})
            </p>
            <div className="flex flex-col gap-1">
              {Object.values(timeline.tools).map((tool) => (
                <p key={tool.tool_id} className="text-muted-foreground">
                  T{tool.tool_id} {tool.name ?? "(unnamed)"} · {tool.shape} · Ø
                  {tool.diameter.toFixed(1)} mm
                </p>
              ))}
            </div>
            <p className="text-muted-foreground">
              Safety z {timeline.safety_height.toFixed(2)} mm · export this program from an
              Export with source type "Program(s)".
            </p>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Estimates cutting, rapid and tool-change time and lists the tools used.
          </p>
        )}
      </FormSection>
    </div>
  )
}
