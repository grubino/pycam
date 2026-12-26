import { useEffect, useRef } from "react"
import type { ChangeEvent } from "react"
import { FileUp, FolderPlus, Loader2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Toaster } from "@/components/ui/sonner"
import { Inspector } from "@/features/inspector/Inspector"
import { Sidebar } from "@/features/Sidebar"
import { TopBar } from "@/features/TopBar"
import { useCamStore } from "@/store/camStore"
import { Viewport } from "@/three/Viewport"

function WelcomeScreen() {
  const createProject = useCamStore((state) => state.createProject)
  const importYamlFile = useCamStore((state) => state.importYamlFile)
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
            Create an empty project, or import a legacy PyCAM YAML flow description.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Button onClick={() => void createProject()} className="w-full justify-center">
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
            className="w-full justify-center"
          >
            <FileUp data-icon="inline-start" />
            Import YAML flow
          </Button>
        </CardContent>
      </Card>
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
  const bootstrap = useCamStore((state) => state.bootstrap)

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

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
