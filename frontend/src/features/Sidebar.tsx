import { useRef } from "react"
import type { ChangeEvent, ReactNode } from "react"
import {
  Boxes,
  Cpu,
  FileCode2,
  FileOutput,
  FlaskConical,
  ListChecks,
  ListOrdered,
  Loader2,
  Package,
  Plus,
  Route,
  Ruler,
  Settings2,
  SlidersHorizontal,
  Upload,
  Wrench,
} from "lucide-react"
import type { LucideIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import type { CollectionKey } from "@/api/types"
import { cn } from "@/lib/utils"
import {
  defaultBounds,
  defaultExport,
  defaultExportSettings,
  defaultMachine,
  defaultMaterial,
  defaultModelCopy,
  defaultProcess,
  defaultProgram,
  defaultStock,
  defaultTask,
  defaultTool,
  defaultToolpath,
} from "@/features/defaults"
import { useCamStore } from "@/store/camStore"

interface SidebarItem {
  name: string
  subtitle: string
}

function CollectionSection({
  collection,
  title,
  icon: Icon,
  items,
  onAdd,
  addTitle,
  extraAction,
  busyLabel,
  addDisabled = false,
}: {
  collection: CollectionKey
  title: string
  icon: LucideIcon
  items: SidebarItem[]
  onAdd: () => void
  addTitle: string
  extraAction?: ReactNode
  busyLabel?: string
  addDisabled?: boolean
}) {
  const selection = useCamStore((state) => state.selection)
  const select = useCamStore((state) => state.select)

  return (
    <div className="flex flex-col gap-1 px-2 py-1.5">
      <div className="flex items-center justify-between px-1 py-0.5">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
          <Icon className="size-3.5" />
          {title}
          <span className="font-normal text-muted-foreground/60">{items.length}</span>
        </div>
        <div className="flex items-center gap-0.5">
          {extraAction}
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={onAdd}
            disabled={addDisabled}
            title={addTitle}
            aria-label={addTitle}
          >
            <Plus />
          </Button>
        </div>
      </div>
      {busyLabel ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-1.5 px-2 py-0.5 text-[11px] text-muted-foreground"
        >
          <Loader2 className="size-3 shrink-0 animate-spin" />
          <span className="truncate">{busyLabel}</span>
        </div>
      ) : null}
      {items.length === 0 ? (
        <p className="px-2 py-0.5 text-[11px] text-muted-foreground/60">Empty</p>
      ) : (
        <div className="flex flex-col gap-0.5">
          {items.map((item) => {
            const active =
              selection?.collection === collection && selection.name === item.name
            return (
              <button
                key={item.name}
                type="button"
                onClick={() => select(collection, item.name)}
                className={cn(
                  "flex w-full flex-col rounded-md px-2 py-1 text-left transition-colors hover:bg-sidebar-accent/60",
                  active
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-sidebar-foreground/80",
                )}
              >
                <span className="truncate text-[13px] font-medium">{item.name}</span>
                {item.subtitle ? (
                  <span className="truncate text-[10px] text-muted-foreground">
                    {item.subtitle}
                  </span>
                ) : null}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function GCodeSection() {
  const assets = useCamStore((state) => state.assets)
  const uploading = useCamStore((state) => state.uploadingGcode)
  const visibleBackplot = useCamStore((state) => state.visibleBackplot)
  const backplotLoading = useCamStore((state) => state.backplotLoading)
  const uploadGCode = useCamStore((state) => state.uploadGCode)
  const showBackplot = useCamStore((state) => state.showBackplot)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const gcodeAssets = assets.filter((asset) => asset.kind === "gcode")

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (file) {
      void uploadGCode(file)
    }
  }

  return (
    <div className="flex flex-col gap-1 px-2 py-1.5">
      <div className="flex items-center justify-between px-1 py-0.5">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
          <FileCode2 className="size-3.5" />
          G-code
          <span className="font-normal text-muted-foreground/60">{gcodeAssets.length}</span>
        </div>
        <div className="flex items-center gap-0.5">
          <input
            ref={inputRef}
            type="file"
            accept=".nc,.ngc,.gcode,.gco,.tap,.cnc"
            className="hidden"
            onChange={handleFile}
          />
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={() => inputRef.current?.click()}
            disabled={uploading !== null}
            title={
              uploading
                ? `Uploading ${uploading}...`
                : "Import G-code file (NC, NGC, GCODE, TAP)"
            }
            aria-label={uploading ? "Uploading G-code file" : "Import G-code file"}
            aria-busy={uploading !== null}
          >
            {uploading ? <Loader2 className="animate-spin" /> : <Upload />}
          </Button>
        </div>
      </div>
      {uploading ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-1.5 px-2 py-0.5 text-[11px] text-muted-foreground"
        >
          <Loader2 className="size-3 shrink-0 animate-spin" />
          <span className="truncate">Uploading {uploading}...</span>
        </div>
      ) : null}
      {gcodeAssets.length === 0 ? (
        <p className="px-2 py-0.5 text-[11px] text-muted-foreground/60">
          Upload .nc / .gcode to backplot
        </p>
      ) : (
        <div className="flex flex-col gap-0.5">
          {gcodeAssets.map((asset) => {
            const active = visibleBackplot === asset.id
            const loading = backplotLoading === asset.id
            const meta = asset.meta
            return (
              <button
                key={asset.id}
                type="button"
                onClick={() => void showBackplot(asset.id)}
                disabled={loading}
                className={cn(
                  "flex w-full flex-col rounded-md px-2 py-1 text-left transition-colors hover:bg-sidebar-accent/60 disabled:opacity-70",
                  active
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-sidebar-foreground/80",
                )}
              >
                <span className="flex min-w-0 items-center gap-1.5 text-[13px] font-medium">
                  {loading ? <Loader2 className="size-3 shrink-0 animate-spin" /> : null}
                  <span className="truncate">{asset.filename}</span>
                </span>
                <span className="truncate text-[10px] text-muted-foreground">
                  {meta.move_count ?? 0} moves · {meta.line_count ?? 0} lines
                  {(meta.tool_count ?? 0) > 0 ? ` · ${meta.tool_count} tools` : ""}
                </span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function Sidebar() {
  const doc = useCamStore((state) => state.doc)
  const toolpathList = useCamStore((state) => state.toolpathList)
  const addItem = useCamStore((state) => state.addItem)
  const uploadModel = useCamStore((state) => state.uploadModel)
  const uploadingModel = useCamStore((state) => state.uploadingModel)
  const uploadInputRef = useRef<HTMLInputElement | null>(null)

  const handleModelFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ""
    if (file) {
      void uploadModel(file)
    }
  }

  const addModel = () => {
    if (uploadingModel) return
    const copy = defaultModelCopy(doc)
    if (copy) {
      addItem("models", copy, "model")
    } else {
      uploadInputRef.current?.click()
    }
  }

  const generatedNames = new Set(toolpathList.map((entry) => entry.name))

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground">
      <div className="flex h-12 shrink-0 items-center border-b border-sidebar-border px-4 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
        Project
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <div className="flex flex-col gap-1 pb-4">
          <CollectionSection
            collection="models"
            title="Models"
            icon={Boxes}
            items={Object.keys(doc.models).map((name) => {
              const source = doc.models[name].source
              let subtitle: string = source.type
              if (source.type === "asset") subtitle = "uploaded asset"
              else if (source.type === "copy") subtitle = `copy of ${source.original ?? "?"}`
              else if (source.type === "support_bridges")
                subtitle = `bridges (${source.layout ?? "grid"})`
              else if (source.type === "model")
                subtitle = `combines ${source.items?.length ?? 0} model(s)`
              return { name, subtitle }
            })}
            onAdd={addModel}
            addTitle={
              Object.keys(doc.models).length > 0 ? "Add model copy" : "Import model file"
            }
            addDisabled={uploadingModel !== null}
            busyLabel={uploadingModel ? `Uploading ${uploadingModel}...` : undefined}
            extraAction={
              <>
                <input
                  ref={uploadInputRef}
                  type="file"
                  accept=".stl,.dxf,.svg"
                  className="hidden"
                  onChange={handleModelFile}
                />
                <Button
                  variant="ghost"
                  size="icon-xs"
                  onClick={() => uploadInputRef.current?.click()}
                  disabled={uploadingModel !== null}
                  title={
                    uploadingModel
                      ? `Uploading ${uploadingModel}...`
                      : "Import model file (STL, DXF, SVG)"
                  }
                  aria-label={uploadingModel ? "Uploading model file" : "Import model file"}
                  aria-busy={uploadingModel !== null}
                >
                  {uploadingModel ? <Loader2 className="animate-spin" /> : <Upload />}
                </Button>
              </>
            }
          />
          <CollectionSection
            collection="tools"
            title="Tools"
            icon={Wrench}
            items={Object.keys(doc.tools).map((name) => {
              const tool = doc.tools[name]
              return {
                name,
                subtitle: `${tool.shape} · Ø${(tool.diameter ?? 0).toFixed(1)} mm`,
              }
            })}
            onAdd={() => addItem("tools", defaultTool(), "tool")}
            addTitle="Add tool"
          />
          <CollectionSection
            collection="materials"
            title="Materials"
            icon={FlaskConical}
            items={Object.keys(doc.materials).map((name) => {
              const material = doc.materials[name]
              return {
                name,
                subtitle: `vc ${material.cutting_speed} m/min · ${material.chipload_factor}`,
              }
            })}
            onAdd={() => addItem("materials", defaultMaterial(), "material")}
            addTitle="Add material"
          />
          <CollectionSection
            collection="machines"
            title="Machines"
            icon={Cpu}
            items={Object.keys(doc.machines).map((name) => {
              const machine = doc.machines[name]
              return {
                name,
                subtitle: `${machine.work_area.x}×${machine.work_area.y}×${machine.work_area.z} mm`,
              }
            })}
            onAdd={() => addItem("machines", defaultMachine(), "machine")}
            addTitle="Add machine"
          />
          <CollectionSection
            collection="processes"
            title="Processes"
            icon={SlidersHorizontal}
            items={Object.keys(doc.processes).map((name) => ({
              name,
              subtitle: doc.processes[name].strategy,
            }))}
            onAdd={() => addItem("processes", defaultProcess(), "process")}
            addTitle="Add process"
          />
          <CollectionSection
            collection="bounds"
            title="Bounds"
            icon={Ruler}
            items={Object.keys(doc.bounds).map((name) => ({
              name,
              subtitle: doc.bounds[name].specification,
            }))}
            onAdd={() => addItem("bounds", defaultBounds(), "bounds")}
            addTitle="Add bounds"
          />
          <CollectionSection
            collection="stock"
            title="Stock"
            icon={Package}
            items={Object.keys(doc.stock).map((name) => ({
              name,
              subtitle: doc.stock[name].material ?? "no material",
            }))}
            onAdd={() => addItem("stock", defaultStock(doc), "stock")}
            addTitle="Add stock"
          />
          <CollectionSection
            collection="tasks"
            title="Tasks"
            icon={ListChecks}
            items={Object.keys(doc.tasks).map((name) => {
              const task = doc.tasks[name]
              return { name, subtitle: `${task.tool || "?"} · ${task.process || "?"}` }
            })}
            onAdd={() => addItem("tasks", defaultTask(doc), "task")}
            addTitle="Add task"
          />
          <CollectionSection
            collection="toolpaths"
            title="Toolpaths"
            icon={Route}
            items={Object.keys(doc.toolpaths).map((name) => {
              const toolpath = doc.toolpaths[name]
              const source =
                toolpath.source.type === "task"
                  ? toolpath.source.item
                  : `copy of ${toolpath.source.original ?? "?"}`
              return {
                name,
                subtitle: `${source || "(not set)"}${
                  generatedNames.has(name) ? " · generated" : ""
                }`,
              }
            })}
            onAdd={() => addItem("toolpaths", defaultToolpath(doc), "toolpath")}
            addTitle="Add toolpath"
          />
          <CollectionSection
            collection="programs"
            title="Programs"
            icon={ListOrdered}
            items={Object.keys(doc.programs).map((name) => ({
              name,
              subtitle: `${doc.programs[name].items.length} toolpaths`,
            }))}
            onAdd={() => addItem("programs", defaultProgram(doc), "program")}
            addTitle="Add program"
          />
          <GCodeSection />
          <CollectionSection
            collection="export_settings"
            title="Export settings"
            icon={Settings2}
            items={Object.keys(doc.export_settings).map((name) => ({
              name,
              subtitle: "gcode",
            }))}
            onAdd={() =>
              addItem("export_settings", defaultExportSettings(), "export_settings")
            }
            addTitle="Add export settings"
          />
          <CollectionSection
            collection="exports"
            title="Exports"
            icon={FileOutput}
            items={Object.keys(doc.exports).map((name) => ({
              name,
              subtitle: doc.exports[name].format.type,
            }))}
            onAdd={() => addItem("exports", defaultExport(doc), "export")}
            addTitle="Add export"
          />
        </div>
      </ScrollArea>
    </aside>
  )
}