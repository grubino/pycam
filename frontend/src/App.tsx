import { useEffect, useRef, useState } from "react"
import type { ChangeEvent, FormEvent } from "react"
import { FileUp, FolderPlus, Loader2, RefreshCw, WifiOff } from "lucide-react"

import {
  apiGet,
  apiPost,
  BACKEND_REACHABLE_EVENT,
  BACKEND_UNREACHABLE_EVENT,
  errorMessage,
} from "@/api/client"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Toaster } from "@/components/ui/sonner"
import { NewProjectDialog } from "@/features/NewProjectDialog"
import { ShortcutsDialog } from "@/features/ShortcutsDialog"
import { Inspector } from "@/features/inspector/Inspector"
import { Sidebar } from "@/features/Sidebar"
import { TopBar } from "@/features/TopBar"
import { useCamStore } from "@/store/camStore"
import { Viewport } from "@/three/Viewport"

interface AuthStatus {
  auth_required: boolean
  authenticated: boolean
}

function LoginScreen({ onLogin }: { onLogin: (token: string) => Promise<void> }) {
  const [token, setToken] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!token.trim() || loading) return
    setLoading(true)
    setError(null)
    try {
      await onLogin(token.trim())
    } catch (loginError) {
      setError(errorMessage(loginError))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-svh items-center justify-center bg-background p-8 text-foreground">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>PyCAM Web access</CardTitle>
          <CardDescription>
            Enter the access token configured on the server (CAM_AUTH_TOKEN).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-3" onSubmit={(event) => void handleSubmit(event)}>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="access-token">Access token</Label>
              <Input
                id="access-token"
                type="password"
                autoComplete="current-password"
                value={token}
                onChange={(event) => setToken(event.target.value)}
                aria-label="Access token"
                disabled={loading}
                autoFocus
              />
            </div>
            {error ? <p className="text-xs text-destructive">{error}</p> : null}
            <Button type="submit" disabled={loading || !token.trim()}>
              {loading ? (
                <Loader2 className="animate-spin" data-icon="inline-start" />
              ) : null}
              Sign in
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}

function OfflineBanner({ onRetry }: { onRetry: () => void }) {
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-2 border-b bg-destructive/10 px-3 py-1.5 text-xs text-destructive"
    >
      <WifiOff className="size-3.5" />
      <span>Connection to the PyCAM backend was lost. Unsaved changes may fail to save.</span>
      <Button variant="outline" size="xs" onClick={onRetry}>
        <RefreshCw data-icon="inline-start" />
        Retry
      </Button>
    </div>
  )
}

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

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName.toLowerCase()
  return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable
}

function App() {
  const bootstrapped = useCamStore((state) => state.bootstrapped)
  const projectId = useCamStore((state) => state.projectId)
  const dirty = useCamStore((state) => state.dirty)
  const bootstrap = useCamStore((state) => state.bootstrap)
  const shortcutsOpen = useCamStore((state) => state.shortcutsOpen)
  const setShortcutsOpen = useCamStore((state) => state.setShortcutsOpen)
  const bootstrapStarted = useRef(false)
  const [auth, setAuth] = useState({
    checked: false,
    required: false,
    authenticated: false,
  })
  const [offline, setOffline] = useState(
    typeof navigator !== "undefined" ? !navigator.onLine : false,
  )

  useEffect(() => {
    // Avoid duplicate API calls (e.g. React StrictMode running effects twice).
    if (bootstrapStarted.current) return
    bootstrapStarted.current = true
    void (async () => {
      try {
        const status = await apiGet<AuthStatus>("/auth/status")
        setAuth({
          checked: true,
          required: status.auth_required,
          authenticated: status.authenticated || !status.auth_required,
        })
        if (!status.auth_required || status.authenticated) {
          await bootstrap()
        }
      } catch {
        setAuth({ checked: true, required: false, authenticated: true })
        await bootstrap()
      }
    })()
  }, [bootstrap])

  useEffect(() => {
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      if (!dirty) return
      event.preventDefault()
      event.returnValue = ""
    }
    const handleOnline = () => setOffline(false)
    const handleOffline = () => setOffline(true)
    const handleUnreachable = () => setOffline(true)
    const handleReachable = () => setOffline(false)
    if (dirty) window.addEventListener("beforeunload", handleBeforeUnload)
    window.addEventListener("online", handleOnline)
    window.addEventListener("offline", handleOffline)
    window.addEventListener(BACKEND_UNREACHABLE_EVENT, handleUnreachable)
    window.addEventListener(BACKEND_REACHABLE_EVENT, handleReachable)
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload)
      window.removeEventListener("online", handleOnline)
      window.removeEventListener("offline", handleOffline)
      window.removeEventListener(BACKEND_UNREACHABLE_EVENT, handleUnreachable)
      window.removeEventListener(BACKEND_REACHABLE_EVENT, handleReachable)
    }
  }, [dirty])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const modifier = event.ctrlKey || event.metaKey
      if (event.key === "?" && !modifier && !event.altKey &&
          !isEditableTarget(event.target)) {
        event.preventDefault()
        setShortcutsOpen(!shortcutsOpen)
        return
      }
      if (event.key === "Escape" && shortcutsOpen) {
        setShortcutsOpen(false)
        return
      }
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
        const canHistory = Boolean(state.projectId && !state.jobBusy && !state.saving)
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
        if (state.projectId && !state.jobBusy && !state.saving &&
            state.redoStack.length > 0) {
          event.preventDefault()
          state.redo()
        }
      }
    }
    window.addEventListener("keydown", handleKeyDown)
    return () => window.removeEventListener("keydown", handleKeyDown)
  }, [shortcutsOpen, setShortcutsOpen])

  const handleLogin = async (token: string) => {
    await apiPost("/auth/session", { token })
    setAuth({ checked: true, required: true, authenticated: true })
    await bootstrap()
  }

  if (!auth.checked) {
    return (
      <div className="flex h-svh items-center justify-center bg-background text-foreground">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />
          Connecting...
        </div>
      </div>
    )
  }

  if (auth.required && !auth.authenticated) {
    return (
      <>
        <LoginScreen onLogin={handleLogin} />
        <Toaster />
      </>
    )
  }

  return (
    <div className="flex h-svh flex-col overflow-hidden bg-background text-foreground">
      <TopBar />
      {offline ? <OfflineBanner onRetry={() => window.location.reload()} /> : null}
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
      <ShortcutsDialog />
    </div>
  )
}

export default App
