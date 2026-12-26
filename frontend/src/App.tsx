import { useEffect, useRef, useState } from "react"
import type { ChangeEvent } from "react"
import { FileUp, FolderPlus, Loader2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Toaster } from "@/components/ui/sonner"
import { NewProjectDialog } from "@/features/NewProjectDialog"
import { Inspector } from "@/features/inspector/Inspector"
import { Sidebar } from "@/features/Sidebar"
import { TopBar } from "@/features/TopBar"
import { useCamStore } from "@/store/camStore"
import { Viewport } from "@/three/Viewport"

function WelcomeScreen() {
  const importYamlFile = useCamStore((state) => state.importYamlFile)
  const importingYaml = useCamStore((state) => state.importingYaml)
  const [newProjectOpen, setNewProjectOpen] = useState(false)
  const yamlInputRef = useRef<HTMLInputElement | null>(null)

  const handleYaml = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (file) {
      void importYamlFile(file)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 items-center justify-center bg-background p-8">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <CardTitle>Start a CAM project</CardTitle>
          <CardDescription>
            Create a project from a template or an empty project, or import a legacy PyCAM YAML
            flow description.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Button
            onClick={() => setNewProjectOpen(true)}
            disabled={importingYaml !== null}
            className="w-full justify-center"
          >
            <FolderPlus data-icon="inline-start" />
            New project
          </Button>
          <input
            ref={yamlInputRef}
            type="file"
            accept=".yml,.yaml"
            className="hidden"
            onChange={handleYaml}
          />
          <Button
            variant="outline"
            onClick={() => yamlInputRef.current?.click()}
            disabled={importingYaml !== null}
            aria-busy={importingYaml !== null}
            className="w-full justify-center"
          >
            {importingYaml ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <FileUp data-icon="inline-start" />
            )}
            <span className="max-w-60 truncate">
              {importingYaml ? `Importing ${importingYaml}...` : "Import YAML flow"}
            </span>
          </Button>
        </CardContent>
      </Card>
      <NewProjectDialog open={newProjectOpen} onOpenChange={setNewProjectOpen} />
    </div>
  )
}

function Workspace() {
  return (
    <div className="flex min-h-0 flex-1">
      <Sidebar />
      <Viewport />
      <Inspector />
    </div>
  )
}

function App() {
  const bootstrapped = useCamStore((state) => state.bootstrapped)
  const projectId = useCamStore((state) => state.projectId)
  const dirty = useCamStore((state) => state.dirty)
  const bootstrap = useCamStore((state) => state.bootstrap)
  const bootstrapStarted = useRef(false)

  useEffect(() => {
    // Avoid duplicate API calls (e.g. React StrictMode running effects twice).
    if (bootstrapStarted.current) return
    bootstrapStarted.current = true
    void bootstrap()
  }, [bootstrap])

  useEffect(() => {
    if (!dirty) return
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ""
    }
    window.addEventListener("beforeunload", handleBeforeUnload)
    return () => window.removeEventListener("beforeunload", handleBeforeUnload)
  }, [dirty])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const modifier = event.ctrlKey || event.metaKey
      if (!modifier || event.altKey) return
      const key = event.key.toLowerCase()
      if (key === "s") {
        if (event.shiftKey) return
        const state = useCamStore.getState()
        if (state.projectId && !state.saving) {
          event.preventDefault()
          void state.saveProject()
        }
        return
      }
      if (key === "z") {
        const state = useCamStore.getState()
        const canHistory = Boolean(
          state.projectId && !state.jobBusy && !state.saving,
        )
        if (event.shiftKey) {
          if (canHistory && state.redoStack.length > 0) {
            event.preventDefault()
            state.redo()
          }
        } else if (canHistory && state.undoStack.length > 0) {
          event.preventDefault()
          state.undo()
        }
        return
      }
      if (key === "y") {
        const state = useCamStore.getState()
        if (
          state.projectId &&
          !state.jobBusy &&
          !state.saving &&
          state.redoStack.length > 0
        ) {
          event.preventDefault()
          state.redo()
        }
      }
    }
    window.addEventListener("keydown", handleKeyDown)
    return () => window.removeEventListener("keydown", handleKeyDown)
  }, [])

  return (
    <div className="flex h-svh flex-col overflow-hidden bg-background text-foreground">
      <TopBar />
      {!bootstrapped ? (
        <div className="flex flex-1 items-center justify-center">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            Loading workspace...
          </div>
        </div>
      ) : projectId ? (
        <Workspace />
      ) : (
        <WelcomeScreen />
      )}
      <Toaster />
    </div>
  )
}

export default App
