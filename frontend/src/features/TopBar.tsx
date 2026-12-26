import { useRef } from "react"
import type { ChangeEvent } from "react"
import { Boxes, FileUp, Loader2, Play, Plus, Save } from "lucide-react"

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
import { useCamStore } from "@/store/camStore"

const NONE_VALUE = "__none__"

export function TopBar() {
  const projects = useCamStore((state) => state.projects)
  const projectId = useCamStore((state) => state.projectId)
  const projectName = useCamStore((state) => state.projectName)
  const dirty = useCamStore((state) => state.dirty)
  const saving = useCamStore((state) => state.saving)
  const selection = useCamStore((state) => state.selection)
  const jobBusy = useCamStore((state) => state.jobBusy)
  const openProject = useCamStore((state) => state.openProject)
  const createProject = useCamStore((state) => state.createProject)
  const importYamlFile = useCamStore((state) => state.importYamlFile)
  const setProjectName = useCamStore((state) => state.setProjectName)
  const saveProject = useCamStore((state) => state.saveProject)
  const generateToolpath = useCamStore((state) => state.generateToolpath)
  const generateTask = useCamStore((state) => state.generateTask)

  const yamlInputRef = useRef<HTMLInputElement | null>(null)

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

  const handleYamlFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (file) {
      void importYamlFile(file)
    }
  }

  return (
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
            void openProject(next)
          }
        }}
        disabled={projectItems.length === 0}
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
        onClick={() => void createProject()}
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
        title="Import legacy YAML flow"
        aria-label="Import legacy YAML flow"
      >
        <FileUp />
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
        title="Save project"
      >
        {saving ? (
          <Loader2 className="animate-spin" data-icon="inline-start" />
        ) : (
          <Save data-icon="inline-start" />
        )}
        Save
      </Button>
      <div className="flex-1" />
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
  )
}
