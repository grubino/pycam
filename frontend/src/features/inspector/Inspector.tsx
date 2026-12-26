import { Trash2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import type { CollectionKey } from "@/api/types"
import { BoundsEditor } from "@/features/inspector/BoundsEditor"
import { ExportEditor } from "@/features/inspector/ExportEditor"
import { ExportSettingsEditor } from "@/features/inspector/ExportSettingsEditor"
import { MachineEditor } from "@/features/inspector/MachineEditor"
import { MaterialEditor } from "@/features/inspector/MaterialEditor"
import { ModelEditor } from "@/features/inspector/ModelEditor"
import { ProcessEditor } from "@/features/inspector/ProcessEditor"
import { ProgramEditor } from "@/features/inspector/ProgramEditor"
import { StockEditor } from "@/features/inspector/StockEditor"
import { TaskEditor } from "@/features/inspector/TaskEditor"
import { ToolEditor } from "@/features/inspector/ToolEditor"
import { ToolpathEditor } from "@/features/inspector/ToolpathEditor"
import { useCamStore } from "@/store/camStore"

const COLLECTION_TITLES: Record<CollectionKey, string> = {
  models: "Model",
  tools: "Tool",
  materials: "Material",
  machines: "Machine",
  processes: "Process",
  bounds: "Bounds",
  stock: "Stock",
  tasks: "Task",
  toolpaths: "Toolpath",
  programs: "Program",
  export_settings: "Export settings",
  exports: "Export",
}

function EditorFor({ collection, name }: { collection: CollectionKey; name: string }) {
  switch (collection) {
    case "models":
      return <ModelEditor name={name} />
    case "tools":
      return <ToolEditor name={name} />
    case "materials":
      return <MaterialEditor name={name} />
    case "machines":
      return <MachineEditor name={name} />
    case "processes":
      return <ProcessEditor name={name} />
    case "bounds":
      return <BoundsEditor name={name} />
    case "stock":
      return <StockEditor name={name} />
    case "tasks":
      return <TaskEditor name={name} />
    case "toolpaths":
      return <ToolpathEditor name={name} />
    case "programs":
      return <ProgramEditor name={name} />
    case "export_settings":
      return <ExportSettingsEditor name={name} />
    case "exports":
      return <ExportEditor name={name} />
  }
}

export function Inspector() {
  const selection = useCamStore((state) => state.selection)
  const removeItem = useCamStore((state) => state.removeItem)

  if (!selection) {
    return (
      <aside className="flex h-full w-[340px] shrink-0 flex-col border-l bg-background">
        <div className="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
          Select an item in the project panel or add a new one to edit its settings.
        </div>
      </aside>
    )
  }

  return (
    <aside className="flex h-full w-[340px] shrink-0 flex-col border-l bg-background">
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b px-4">
        <div className="flex min-w-0 flex-col">
          <span className="text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
            {COLLECTION_TITLES[selection.collection]}
          </span>
          <span className="truncate font-heading text-sm font-medium">{selection.name}</span>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => removeItem(selection.collection, selection.name)}
          title="Delete item"
          aria-label="Delete item"
        >
          <Trash2 />
        </Button>
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <div className="p-4 pb-10">
          <EditorFor collection={selection.collection} name={selection.name} />
        </div>
      </ScrollArea>
    </aside>
  )
}
