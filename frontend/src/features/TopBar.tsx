import { useRef, useState } from "react"
import type { ChangeEvent } from "react"
import {
  BookmarkPlus,
  Boxes,
  Copy,
  Download,
  FileUp,
  History,
  Keyboard,
  Loader2,
  Play,
  Plus,
  Redo2,
  Save,
  Square,
  Trash2,
  Undo2,
} from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { JobHistoryPanel } from "@/features/JobHistoryPanel"
import { NewProjectDialog } from "@/features/NewProjectDialog"
import { SaveTemplateDialog } from "@/features/PresetDialogs"
import { DeleteProjectDialog, UnsavedChangesDialog } from "@/features/ProjectDialogs"
import { useCamStore } from "@/store/camStore"

const NONE_VALUE = "__none__"

export function TopBar() {
  const projects = useCamStore((state) => state.projects)
  const projectId = useCamStore((state) => state.projectId)
  const projectName = useCamStore((state) => state.projectName)
  const dirty = useCamStore((state) => state.dirty)
  const saving = useCamStore((state) => state.saving)
  const importingYaml = useCamStore((state) => state.importingYaml)
  const selection = useCamStore((state) => state.selection)
  const jobBusy = useCamStore((state) => state.jobBusy)
  const activeJob = useCamStore((state) => state.activeJob)
  const cancellingJob = useCamStore((state) => state.cancellingJob)
  const openProject = useCamStore((state) => state.openProject)
  const importYamlFile = useCamStore((state) => state.importYamlFile)
  const setProjectName = useCamStore((state) => state.setProjectName)
  const saveProject = useCamStore((state) => state.saveProject)
  const undo = useCamStore((state) => state.undo)
  const redo = useCamStore((state) => state.redo)
  const canUndo = useCamStore((state) => state.undoStack.length > 0)
  const canRedo = useCamStore((state) => state.redoStack.length > 0)
  const undoLabel = useCamStore(
    (state) => state.undoStack[state.undoStack.length - 1]?.label ?? null,
  )
  const redoLabel = useCamStore(
    (state) => state.redoStack[state.redoStack.length - 1]?.label ?? null,
  )
  const duplicateProject = useCamStore((state) => state.duplicateProject)
  const deleteProject = useCamStore((state) => state.deleteProject)
  const exportProjectYaml = useCamStore((state) => state.exportProjectYaml)
  const createProjectTemplate = useCamStore((state) => state.createProjectTemplate)
  const setShortcutsOpen = useCamStore((state) => state.setShortcutsOpen)
  const generateToolpath = useCamStore((state) => state.generateToolpath)
  const generateTask = useCamStore((state) => state.generateTask)
  const cancelActiveJob = useCamStore((state) => state.cancelActiveJob)

  const yamlInputRef = useRef<HTMLInputElement | null>(null)
  const [newProjectOpen, setNewProjectOpen] = useState(false)
  const [pendingGuard, setPendingGuard] = useState<{
    target: string
    action: () => void | Promise<void>
  } | null>(null)
  const [guardSaving, setGuardSaving] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [templateOpen, setTemplateOpen] = useState(false)
  const [templateSaving, setTemplateSaving] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)

  const projectItems = projects.map((project) => ({ value: project.id, label: project.name }))
  const selectItems =
    projectId === null
      ? [
          {
            value: NONE_VALUE,
            label: projectItems.length > 0 ? "Select a project" : "No projects yet",
          },
          ...projectItems,
        ]
      : projectItems

  const canGenerate =
    selection?.collection === "toolpaths" || selection?.collection === "tasks"

  const handleGenerate = () => {
    if (!selection) return
    if (selection.collection === "toolpaths") {
      void generateToolpath(selection.name)
    } else if (selection.collection === "tasks") {
      void generateTask(selection.name)
    }
  }

  const runGuarded = (target: string, action: () => void | Promise<void>) => {
    if (dirty) {
      setPendingGuard({ target, action })
    } else {
      void action()
    }
  }

  const handleYamlFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (file) {
      runGuarded("importing a YAML flow", () => importYamlFile(file))
    }
  }

  const handleGuardDiscard = () => {
    const pending = pendingGuard
    setPendingGuard(null)
    if (pending) void pending.action()
  }

  const handleGuardSave = async () => {
    if (!pendingGuard || guardSaving) return
    setGuardSaving(true)
    const saved = await saveProject({ silent: true })
    setGuardSaving(false)
    if (saved) {
      const pending = pendingGuard
      setPendingGuard(null)
      void pending.action()
    }
  }

  const handleDuplicate = async () => {
    if (!projectId || jobBusy || duplicating) return
    setDuplicating(true)
    await duplicateProject()
    setDuplicating(false)
  }

  const handleExport = async () => {
    if (!projectId || jobBusy || exporting) return
    setExporting(true)
    await exportProjectYaml()
    setExporting(false)
  }

  const handleDeleteConfirm = async () => {
    if (!projectId || deleting) return
    setDeleting(true)
    const deleted = await deleteProject(projectId)
    setDeleting(false)
    if (deleted) setDeleteOpen(false)
  }

  const handleSaveTemplate = async (
    name: string,
    description: string,
    includeModels: boolean,
  ) => {
    if (templateSaving) return
    setTemplateSaving(true)
    const saved = await createProjectTemplate(name, description, { includeModels })
    setTemplateSaving(false)
    if (saved) setTemplateOpen(false)
  }

  return (
    <>
    <header className="flex h-12 shrink-0 items-center gap-2 border-b bg-background px-3">
      <div className="flex items-center gap-2 pr-1">
        <div className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
          <Boxes className="size-4" />
        </div>
        <span className="hidden font-heading text-sm font-semibold sm:inline">PyCAM Web</span>
      </div>
      <div className="h-6 w-px bg-border" />
      <Select
        items={selectItems}
        value={projectId ?? NONE_VALUE}
        onValueChange={(next) => {
          if (typeof next === "string" && next !== NONE_VALUE && next !== projectId) {
            runGuarded("switching projects", () => openProject(next))
          }
        }}
        disabled={projectItems.length === 0 || jobBusy}
      >
        <SelectTrigger size="sm" className="w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {selectItems.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => runGuarded("creating a new project", () => setNewProjectOpen(true))}
        disabled={jobBusy}
        title="New project"
        aria-label="New project"
      >
        <Plus />
      </Button>
      <input
        ref={yamlInputRef}
        type="file"
        accept=".yml,.yaml"
        className="hidden"
        onChange={handleYamlFile}
      />
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => yamlInputRef.current?.click()}
        disabled={importingYaml !== null || jobBusy}
        title={
          importingYaml ? `Importing ${importingYaml}...` : "Import legacy YAML flow"
        }
        aria-label={importingYaml ? "Importing YAML flow" : "Import legacy YAML flow"}
        aria-busy={importingYaml !== null}
      >
        {importingYaml ? <Loader2 className="animate-spin" /> : <FileUp />}
      </Button>
      <div className="mx-1 h-6 w-px bg-border" />
      <Input
        value={projectName}
        onChange={(event) => setProjectName(event.target.value)}
        disabled={!projectId}
        className="h-8 w-44"
        placeholder="Project name"
        aria-label="Project name"
      />
      {dirty ? (
        <Badge variant="secondary" title="Unsaved changes">
          Unsaved
        </Badge>
      ) : null}
      <Button
        variant="outline"
        size="sm"
        onClick={() => void saveProject()}
        disabled={!projectId || saving}
        title="Save project (Ctrl+S)"
      >
        {saving ? (
          <Loader2 className="animate-spin" data-icon="inline-start" />
        ) : (
          <Save data-icon="inline-start" />
        )}
        Save
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={undo}
        disabled={!projectId || jobBusy || saving || !canUndo}
        title={canUndo && undoLabel ? `Undo ${undoLabel} (Ctrl+Z)` : "Undo (Ctrl+Z)"}
        aria-label="Undo"
      >
        <Undo2 />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={redo}
        disabled={!projectId || jobBusy || saving || !canRedo}
        title={
          canRedo && redoLabel
            ? `Redo ${redoLabel} (Ctrl+Shift+Z / Ctrl+Y)`
            : "Redo (Ctrl+Shift+Z / Ctrl+Y)"
        }
        aria-label="Redo"
      >
        <Redo2 />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => void handleDuplicate()}
        disabled={!projectId || jobBusy || duplicating}
        title="Duplicate project"
        aria-label="Duplicate project"
      >
        {duplicating ? <Loader2 className="animate-spin" /> : <Copy />}
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => void handleExport()}
        disabled={!projectId || jobBusy || exporting}
        title="Export project as YAML"
        aria-label="Export project as YAML"
      >
        {exporting ? <Loader2 className="animate-spin" /> : <Download />}
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setTemplateOpen(true)}
        disabled={!projectId || jobBusy}
        title="Save project as template"
        aria-label="Save project as template"
      >
        <BookmarkPlus />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setDeleteOpen(true)}
        disabled={!projectId || jobBusy || deleting}
        title="Delete project"
        aria-label="Delete project"
        className="text-destructive hover:text-destructive"
      >
        <Trash2 />
      </Button>
      <div className="flex-1" />
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setHistoryOpen(true)}
        disabled={!projectId}
        title="Job history"
        aria-label="Job history"
      >
        <History />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setShortcutsOpen(true)}
        title="Keyboard shortcuts"
        aria-label="Keyboard shortcuts"
      >
        <Keyboard />
      </Button>
      {jobBusy && activeJob ? (
        <Button
          variant="outline"
          size="sm"
          onClick={() => void cancelActiveJob()}
          disabled={cancellingJob}
          title="Cancel running job"
          aria-label="Cancel running job"
        >
          {cancellingJob ? (
            <Loader2 className="animate-spin" data-icon="inline-start" />
          ) : (
            <Square data-icon="inline-start" />
          )}
          {cancellingJob ? "Cancelling..." : "Cancel"}
        </Button>
      ) : null}
      <Button
        size="sm"
        onClick={handleGenerate}
        disabled={!canGenerate || jobBusy}
        title={
          canGenerate
            ? "Generate the selected toolpath or task"
            : "Select a toolpath or task to generate"
        }
      >
        {jobBusy ? (
          <Loader2 className="animate-spin" data-icon="inline-start" />
        ) : (
          <Play data-icon="inline-start" />
        )}
        Generate
      </Button>
    </header>
    <NewProjectDialog open={newProjectOpen} onOpenChange={setNewProjectOpen} />
    <UnsavedChangesDialog
      open={pendingGuard !== null}
      projectName={projectName}
      actionLabel={pendingGuard?.target ?? ""}
      saving={guardSaving}
      onCancel={() => {
        if (!guardSaving) setPendingGuard(null)
      }}
      onDiscard={handleGuardDiscard}
      onSave={() => void handleGuardSave()}
    />
    <DeleteProjectDialog
      open={deleteOpen}
      projectName={projectName}
      deleting={deleting}
      onCancel={() => {
        if (!deleting) setDeleteOpen(false)
      }}
      onConfirm={() => void handleDeleteConfirm()}
    />
    {templateOpen ? (
      <SaveTemplateDialog
        open
        defaultName={projectName ? `${projectName} template` : "My template"}
        saving={templateSaving}
        onCancel={() => {
          if (!templateSaving) setTemplateOpen(false)
        }}
        onSave={(name, description, includeModels) =>
          void handleSaveTemplate(name, description, includeModels)
        }
      />
    ) : null}
    <JobHistoryPanel open={historyOpen} onOpenChange={setHistoryOpen} />
    </>
  )
}
