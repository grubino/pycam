import { Keyboard } from "lucide-react"

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { useCamStore } from "@/store/camStore"

const SHORTCUTS: { keys: string[]; description: string }[] = [
  { keys: ["Ctrl/Cmd", "Z"], description: "Undo last project edit" },
  { keys: ["Ctrl/Cmd", "Shift", "Z"], description: "Redo" },
  { keys: ["Ctrl", "Y"], description: "Redo (Windows/Linux alias)" },
  { keys: ["Ctrl/Cmd", "S"], description: "Save project" },
  { keys: ["?"], description: "Show this shortcut help" },
]

export function ShortcutsDialog() {
  const open = useCamStore((state) => state.shortcutsOpen)
  const setOpen = useCamStore((state) => state.setShortcutsOpen)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Keyboard className="size-4" />
            Keyboard shortcuts
          </DialogTitle>
          <DialogDescription>
            Shortcuts work while editing a project; text fields use the same application history.
          </DialogDescription>
        </DialogHeader>
        <dl className="flex flex-col gap-2 text-sm">
          {SHORTCUTS.map((shortcut) => (
            <div
              key={shortcut.description}
              className="flex items-center justify-between gap-3 rounded-md border px-3 py-2"
            >
              <dt className="text-muted-foreground">{shortcut.description}</dt>
              <dd className="flex shrink-0 items-center gap-1">
                {shortcut.keys.map((key) => (
                  <kbd
                    key={key}
                    className="rounded border bg-muted px-1.5 py-0.5 font-mono text-[11px]"
                  >
                    {key}
                  </kbd>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      </DialogContent>
    </Dialog>
  )
}
