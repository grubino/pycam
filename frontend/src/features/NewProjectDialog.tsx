import { useRef, useState } from "react"
import type { ChangeEvent } from "react"
import { Check, Download, FolderPlus, Loader2, Trash2, Upload } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import type { ProjectDoc } from "@/api/types"
import { cn } from "@/lib/utils"
import { useCamStore } from "@/store/camStore"

function templateSummary(doc: ProjectDoc): string {
  const parts: string[] = []
  const machineNames = Object.keys(doc.machines)
  if (machineNames.length > 0) {
    parts.push(`machine: ${machineNames.join(", ")}`)
  }
  const addCount = (size: number, label: string) => {
    if (size > 0) parts.push(`${size} ${label}${size === 1 ? "" : "s"}`)
  }
  addCount(Object.keys(doc.tools).length, "tool")
  addCount(Object.keys(doc.processes).length, "process")
  addCount(Object.keys(doc.toolpaths).length, "toolpath")
  addCount(Object.keys(doc.programs).length, "program")
  addCount(Object.keys(doc.exports).length, "export")
  return parts.join(" · ")
}

function optionClass(active: boolean): string {
  return cn(
    "flex w-full flex-col gap-1 rounded-lg border px-3 py-2 text-left transition-colors hover:bg-muted/50",
    active ? "border-primary bg-muted/60 ring-1 ring-primary" : "border-border",
  )
}

export function NewProjectDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const library = useCamStore((state) => state.library)
  const createProject = useCamStore((state) => state.createProject)
  const deleteLibraryPreset = useCamStore((state) => state.deleteLibraryPreset)
  const exportLibrary = useCamStore((state) => state.exportLibrary)
  const importLibrary = useCamStore((state) => state.importLibrary)
  const [name, setName] = useState("")
  const [selected, setSelected] = useState("")
  const [creating, setCreating] = useState(false)
  const [deletingTemplate, setDeletingTemplate] = useState<string | null>(null)
  const [libraryBusy, setLibraryBusy] = useState<"export" | "import" | null>(null)
  const libraryInputRef = useRef<HTMLInputElement | null>(null)

  const templates = Object.entries(library?.templates ?? {})
  const customTemplates = new Set(library?.custom?.templates ?? [])
  const selectedTemplate = selected ? library?.templates[selected] : undefined

  const handleDeleteTemplate = async (templateId: string) => {
    if (deletingTemplate) return
    setDeletingTemplate(templateId)
    const deleted = await deleteLibraryPreset("templates", templateId)
    setDeletingTemplate(null)
    if (deleted && selected === templateId) {
      setSelected("")
    }
  }

  const reset = () => {
    setName("")
    setSelected("")
    setCreating(false)
  }

  const handleOpenChange = (next: boolean) => {
    if (creating) return
    if (!next) reset()
    onOpenChange(next)
  }

  const handleCreate = async () => {
    if (creating) return
    setCreating(true)
    const created = await createProject(name, selected || null)
    if (created) {
      reset()
      onOpenChange(false)
    } else {
      setCreating(false)
    }
  }

  const handleExportLibrary = async () => {
    if (libraryBusy) return
    setLibraryBusy("export")
    await exportLibrary()
    setLibraryBusy(null)
  }

  const handleLibraryFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (!file || libraryBusy) return
    setLibraryBusy("import")
    await importLibrary(file, "skip")
    setLibraryBusy(null)
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New project</DialogTitle>
          <DialogDescription>
            Start from a blank project, a built-in template, or one of your saved custom templates.
            Templates configure the machine, material, tools, processes and export.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleExportLibrary()}
            disabled={libraryBusy !== null || creating}
            title="Download custom presets and templates as JSON"
          >
            {libraryBusy === "export" ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <Download data-icon="inline-start" />
            )}
            Export library
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => libraryInputRef.current?.click()}
            disabled={libraryBusy !== null || creating}
            title="Import custom presets and templates from a JSON file"
          >
            {libraryBusy === "import" ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <Upload data-icon="inline-start" />
            )}
            Import library
          </Button>
          <input
            ref={libraryInputRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(event) => void handleLibraryFile(event)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="new-project-name">Project name</Label>
          <Input
            id="new-project-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder={selectedTemplate?.name ?? "Untitled project"}
            disabled={creating}
            onKeyDown={(event) => {
              if (event.key === "Enter") void handleCreate()
            }}
          />
        </div>
        <div
          role="radiogroup"
          aria-label="Project template"
          className="flex max-h-72 flex-col gap-1.5 overflow-y-auto pr-1"
        >
          <button
            type="button"
            role="radio"
            aria-checked={selected === ""}
            onClick={() => setSelected("")}
            className={optionClass(selected === "")}
          >
            <span className="flex items-center justify-between gap-2 text-sm font-medium">
              Blank project
              {selected === "" ? <Check className="size-4 text-primary" /> : null}
            </span>
            <span className="text-xs text-muted-foreground">
              Start with an empty project and add collections manually.
            </span>
          </button>
          {templates.map(([id, template]) => {
            const active = selected === id
            const summary = templateSummary(template.doc)
            const custom = customTemplates.has(id)
            return (
              <div key={id} className={cn(optionClass(active), "flex items-start gap-1")}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => setSelected(id)}
                  className="flex flex-1 flex-col gap-1 text-left"
                >
                  <span className="flex items-center justify-between gap-2 text-sm font-medium">
                    <span>
                      {template.name}
                      {custom ? (
                        <span className="ml-1.5 text-[10px] font-normal text-muted-foreground">
                          (custom)
                        </span>
                      ) : null}
                    </span>
                    {active ? <Check className="size-4 shrink-0 text-primary" /> : null}
                  </span>
                  <span className="text-xs text-muted-foreground">{template.description}</span>
                  {summary ? (
                    <span className="text-[11px] text-muted-foreground/80">{summary}</span>
                  ) : null}
                  {template.notes.length > 0 ? (
                    <span className="text-[11px] text-muted-foreground/80">
                      {template.notes.join(" ")}
                    </span>
                  ) : null}
                </button>
                {custom ? (
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    onClick={() => void handleDeleteTemplate(id)}
                    disabled={deletingTemplate !== null}
                    title={`Delete custom template ${template.name}`}
                    aria-label={`Delete custom template ${template.name}`}
                  >
                    {deletingTemplate === id ? (
                      <Loader2 className="animate-spin" />
                    ) : (
                      <Trash2 />
                    )}
                  </Button>
                ) : null}
              </div>
            )
          })}
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={creating}
          >
            Cancel
          </Button>
          <Button onClick={() => void handleCreate()} disabled={creating}>
            {creating ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <FolderPlus data-icon="inline-start" />
            )}
            Create project
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
