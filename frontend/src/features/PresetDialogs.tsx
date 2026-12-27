import { useState } from "react"
import { Loader2, Trash2 } from "lucide-react"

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
import type { LibraryKind } from "@/store/camStore"
import { useCamStore } from "@/store/camStore"

export function SavePresetDialog({
  open,
  title,
  description,
  defaultName,
  saving,
  onCancel,
  onSave,
}: {
  open: boolean
  title: string
  description: string
  defaultName: string
  saving: boolean
  onCancel: () => void
  onSave: (name: string) => void
}) {
  const [name, setName] = useState(defaultName)

  const submit = () => {
    if (!saving && name.trim()) onSave(name.trim())
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next && !saving) onCancel()
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="preset-name">Preset name</Label>
          <Input
            id="preset-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. shop_router"
            disabled={saving}
            onKeyDown={(event) => {
              if (event.key === "Enter") submit()
            }}
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onCancel} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={saving || !name.trim()}>
            {saving ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
            Save preset
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function SaveTemplateDialog({
  open,
  defaultName,
  saving,
  onCancel,
  onSave,
}: {
  open: boolean
  defaultName: string
  saving: boolean
  onCancel: () => void
  onSave: (name: string, description: string, includeModels: boolean) => void
}) {
  const [name, setName] = useState(defaultName)
  const [description, setDescription] = useState("")
  const [includeModels, setIncludeModels] = useState(false)

  const submit = () => {
    if (!saving && name.trim()) onSave(name.trim(), description.trim(), includeModels)
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next && !saving) onCancel()
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Save project as template</DialogTitle>
          <DialogDescription>
            Saves the current project setup (machines, materials, tools, processes, tasks,
            programs and exports) to your custom template library.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="template-name">Template name</Label>
            <Input
              id="template-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. Shop aluminum setup"
              disabled={saving}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="template-description">Description (optional)</Label>
            <Input
              id="template-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="What this template is for"
              disabled={saving}
              onKeyDown={(event) => {
                if (event.key === "Enter") submit()
              }}
            />
          </div>
          <label className="flex items-start gap-2 rounded-md border p-2 text-xs">
            <input
              type="checkbox"
              checked={includeModels}
              onChange={(event) => setIncludeModels(event.target.checked)}
              disabled={saving}
              className="mt-0.5"
            />
            <span>
              <span className="font-medium">Include models</span>
              <span className="block text-muted-foreground">
                Off by default: model references are stripped so templates stay portable across
                projects and asset deletion.
              </span>
            </span>
          </label>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onCancel} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={saving || !name.trim()}>
            {saving ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
            Save template
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function CustomPresetList({ kind, ids }: { kind: LibraryKind; ids: string[] }) {
  const deleteLibraryPreset = useCamStore((state) => state.deleteLibraryPreset)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  if (ids.length === 0) return null

  const handleDelete = async (id: string) => {
    if (deletingId) return
    setDeletingId(id)
    await deleteLibraryPreset(kind, id)
    setDeletingId(null)
  }

  return (
    <div className="flex flex-col gap-1">
      <span className="text-[11px] font-medium text-muted-foreground">Custom presets</span>
      {ids.map((id) => (
        <div
          key={id}
          className="flex items-center justify-between gap-2 rounded-md border px-2 py-1 text-xs"
        >
          <span className="truncate">{id}</span>
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={() => void handleDelete(id)}
            disabled={deletingId !== null}
            title={`Delete custom preset ${id}`}
            aria-label={`Delete custom preset ${id}`}
          >
            {deletingId === id ? <Loader2 className="animate-spin" /> : <Trash2 />}
          </Button>
        </div>
      ))}
    </div>
  )
}
