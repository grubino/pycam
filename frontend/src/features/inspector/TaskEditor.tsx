import { Loader2, Play } from "lucide-react"

import { Button } from "@/components/ui/button"
import { CheckListField, FormSection, SelectField } from "@/components/fields"
import type { TaskDef } from "@/api/types"
import { useCamStore } from "@/store/camStore"

function keyOptions(record: Record<string, unknown>) {
  return Object.keys(record).map((key) => ({ value: key, label: key }))
}

const NO_MACHINE = "__none__"

export function TaskEditor({ name }: { name: string }) {
  const task = useCamStore((state) => state.doc.tasks[name])
  const doc = useCamStore((state) => state.doc)
  const jobBusy = useCamStore((state) => state.jobBusy)
  const generateTask = useCamStore((state) => state.generateTask)
  const updateItem = useCamStore((state) => state.updateItem)
  if (!task) return null

  const patch = (partial: Partial<TaskDef>) => {
    updateItem("tasks", name, { ...task, ...partial })
  }

  return (
    <div className="flex flex-col gap-6">
      <FormSection title="Task">
        <SelectField
          label="Tool"
          value={task.tool}
          options={keyOptions(doc.tools)}
          onChange={(value) => patch({ tool: value })}
        />
        <SelectField
          label="Process"
          value={task.process}
          options={keyOptions(doc.processes)}
          onChange={(value) => patch({ process: value })}
        />
        <SelectField
          label="Bounds"
          value={task.bounds}
          options={keyOptions(doc.bounds)}
          onChange={(value) => patch({ bounds: value })}
        />
        <SelectField
          label="Machine (optional)"
          value={task.machine ?? NO_MACHINE}
          options={[
            { value: NO_MACHINE, label: "No machine" },
            ...keyOptions(doc.machines),
          ]}
          onChange={(value) => patch({ machine: value === NO_MACHINE ? null : value })}
        />
        <CheckListField
          label="Collision models"
          options={Object.keys(doc.models)}
          selected={task.collision_models}
          onChange={(next) => patch({ collision_models: next })}
          emptyText="Import a model first"
        />
      </FormSection>
      <div className="flex flex-col gap-2">
        <Button
          onClick={() => void generateTask(name)}
          disabled={jobBusy || !task.tool || !task.process || !task.bounds}
          title="Generate a toolpath from this task"
        >
          {jobBusy ? (
            <Loader2 className="animate-spin" data-icon="inline-start" />
          ) : (
            <Play data-icon="inline-start" />
          )}
          Generate toolpath from task
        </Button>
        <p className="text-xs text-muted-foreground">
          The generated toolpath is stored under the name "{name}".
        </p>
      </div>
    </div>
  )
}
