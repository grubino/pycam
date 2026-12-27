import { create } from "zustand"
import { toast } from "sonner"

import {
  apiDelete,
  apiDownloadGet,
  apiGet,
  apiGetNegotiated,
  apiPost,
  apiPut,
  apiUpload,
  errorMessage,
} from "@/api/client"
import {
  BINARY_MEDIA_TYPE,
  decodeBackplotBinary,
  decodeGeometryBinary,
  decodeSimulationBinary,
  decodeToolpathBinary,
  normalizeGeometry,
} from "@/api/binary"
import type {
  AnyCollectionItem,
  Asset,
  CollectionKey,
  EngineInfo,
  GCodeBackplot,
  GeometryJson,
  GeometryPayload,
  Job,
  JobStatus,
  LibraryPresets,
  MachineDef,
  MaterialDef,
  ProcessDef,
  ProjectDoc,
  ProjectRecord,
  ProjectSummary,
  SimulationResult,
  TimelineComparison,
  TimelineResult,
  ToolpathResult,
  ToolpathResultSummary,
} from "@/api/types"

export interface Selection {
  collection: CollectionKey
  name: string
}

export interface ExportResultInfo {
  filename: string
  size: number
}

export interface HistoryEntry {
  doc: ProjectDoc
  projectName: string
  selection: Selection | null
  label: string
}

export type LibraryKind = "machines" | "materials" | "processes" | "templates"

export interface CamState {
  engineInfo: EngineInfo | null
  projects: ProjectSummary[]
  bootstrapped: boolean

  projectId: string | null
  projectName: string
  revision: number
  doc: ProjectDoc
  dirty: boolean
  saving: boolean
  uploadingModel: string | null
  importingYaml: string | null
  selection: Selection | null
  undoStack: HistoryEntry[]
  redoStack: HistoryEntry[]
  historyKey: string | null
  historyAt: number

  assets: Asset[]
  geometries: Record<string, GeometryPayload>
  geometryLoading: boolean
  uploadingGcode: string | null
  backplots: Record<string, GCodeBackplot>
  visibleBackplot: string | null
  backplotLoading: string | null

  toolpathList: ToolpathResultSummary[]
  toolpathResults: Record<string, ToolpathResult>
  visibleToolpath: string | null

  activeJob: Job | null
  jobBusy: boolean
  cancellingJob: boolean
  jobsHistory: Job[]
  jobsHistoryLoading: boolean
  shortcutsOpen: boolean

  exportResults: Record<string, ExportResultInfo>
  fitRequest: number

  library: LibraryPresets | null
  simulations: Record<string, SimulationResult>
  visibleSimulation: string | null
  simulating: boolean
  reportingFormat: "html" | "json" | null

  timelines: Record<string, TimelineResult>
  timelineMachines: Record<string, string | null>
  timelineLoadingKey: string | null
  timelineErrorKey: string | null
  comparisons: Record<string, TimelineComparison>

  bootstrap: () => Promise<void>
  openProject: (id: string) => Promise<void>
  createProject: (name?: string, template?: string | null) => Promise<boolean>
  duplicateProject: () => Promise<boolean>
  deleteProject: (projectId?: string) => Promise<boolean>
  exportProjectYaml: () => Promise<boolean>
  importYamlFile: (file: File) => Promise<void>
  setProjectName: (name: string) => void
  saveProject: (options?: { silent?: boolean; refit?: boolean }) => Promise<boolean>
  undo: () => void
  redo: () => void
  refreshLibrary: () => Promise<void>
  exportLibrary: () => Promise<boolean>
  importLibrary: (file: File, mode?: "skip" | "replace" | "rename") => Promise<boolean>
  createMachinePreset: (name: string, preset: MachineDef) => Promise<boolean>
  createMaterialPreset: (name: string, preset: MaterialDef) => Promise<boolean>
  createProcessPreset: (name: string, preset: ProcessDef) => Promise<boolean>
  createProjectTemplate: (
    name: string,
    description?: string,
    options?: { includeModels?: boolean },
  ) => Promise<boolean>
  deleteLibraryPreset: (kind: LibraryKind, id: string) => Promise<boolean>
  loadJobHistory: (projectId?: string) => Promise<void>
  clearJobHistory: () => Promise<void>
  cancelJobById: (jobId: string) => Promise<void>
  downloadJobReport: (job: Job) => Promise<void>
  downloadJobExport: (job: Job) => Promise<void>
  setShortcutsOpen: (open: boolean) => void
  select: (collection: CollectionKey, name: string) => void
  clearSelection: () => void
  updateItem: (collection: CollectionKey, name: string, item: AnyCollectionItem) => void
  addItem: (collection: CollectionKey, item: AnyCollectionItem, baseName: string) => string
  removeItem: (collection: CollectionKey, name: string) => void
  uploadModel: (file: File) => Promise<void>
  uploadGCode: (file: File) => Promise<void>
  showBackplot: (assetId: string) => Promise<void>
  clearVisibleBackplot: () => void
  loadModelGeometries: (projectId: string, modelNames: string[], refit?: boolean) => Promise<void>
  refreshToolpathList: (projectId: string) => Promise<void>
  loadToolpathResult: (name: string) => Promise<void>
  clearVisibleToolpath: () => void
  generateToolpath: (name: string) => Promise<void>
  generateTask: (taskName: string, resultName?: string) => Promise<void>
  runExport: (name: string) => Promise<void>
  cancelActiveJob: () => Promise<void>
  resumeActiveJob: (projectId: string) => Promise<void>
  requestFit: () => void
  loadStoredSimulation: (
    toolpathName: string,
    options?: { show?: boolean },
  ) => Promise<SimulationResult | null>
  simulateToolpath: (
    toolpathName: string,
    stockName: string,
    options?: { resolution?: number | null; tolerance?: number | null },
  ) => Promise<void>
  downloadVerificationReport: (
    toolpathName: string,
    stockName: string,
    options?: { resolution?: number | null; tolerance?: number | null },
    format?: "html" | "json",
  ) => Promise<void>
  showSimulation: (name: string) => void
  clearVisibleSimulation: () => void
  loadTimeline: (toolpathName: string, machine?: string | null) => Promise<void>
  setTimelineMachine: (toolpathName: string, machine: string | null) => Promise<void>
  compareTimelines: (toolpathName: string) => Promise<void>
}

function timelineCacheKey(toolpathName: string, machine: string | null): string {
  return `${toolpathName}::${machine ?? ""}`
}

function clearTimelineCaches() {
  return {
    timelines: {} as Record<string, TimelineResult>,
    comparisons: {} as Record<string, TimelineComparison>,
    timelineLoadingKey: null as string | null,
    timelineErrorKey: null as string | null,
  }
}

function emptyTimelineState() {
  return {
    ...clearTimelineCaches(),
    timelineMachines: {} as Record<string, string | null>,
  }
}

function invalidateTimelineForToolpath(state: CamState, name: string) {
  const timelines = { ...state.timelines }
  for (const key of Object.keys(timelines)) {
    if (key.startsWith(`${name}::`)) {
      delete timelines[key]
    }
  }
  const comparisons = { ...state.comparisons }
  delete comparisons[name]
  const timelineMachines = { ...state.timelineMachines }
  delete timelineMachines[name]
  const timelineErrorKey =
    state.timelineErrorKey?.startsWith(`${name}::`) ? null : state.timelineErrorKey
  const timelineLoadingKey =
    state.timelineLoadingKey?.startsWith(`${name}::`) ? null : state.timelineLoadingKey
  return { timelines, comparisons, timelineMachines, timelineErrorKey, timelineLoadingKey }
}

export function emptyProjectDoc(): ProjectDoc {
  return {
    models: {},
    tools: {},
    processes: {},
    bounds: {},
    tasks: {},
    toolpaths: {},
    programs: {},
    export_settings: {},
    exports: {},
    machines: {},
    materials: {},
    stock: {},
  }
}

function withItem(
  doc: ProjectDoc,
  collection: CollectionKey,
  name: string,
  item: AnyCollectionItem | null,
): ProjectDoc {
  const map = { ...(doc[collection] as Record<string, AnyCollectionItem>) }
  if (item === null) {
    delete map[name]
  } else {
    map[name] = item
  }
  return { ...doc, [collection]: map } as unknown as ProjectDoc
}

function nextName(collection: Record<string, unknown>, base: string): string {
  let index = 1
  while (`${base}${index}` in collection) {
    index += 1
  }
  return `${base}${index}`
}

function isTerminal(status: JobStatus): boolean {
  return status === "completed" || status === "failed" || status === "cancelled"
}

const HISTORY_LIMIT = 80
const HISTORY_COALESCE_MS = 700

function cloneValue<T>(value: T): T {
  if (typeof structuredClone === "function") {
    return structuredClone(value)
  }
  return JSON.parse(JSON.stringify(value)) as T
}

function collectionLabel(collection: CollectionKey): string {
  return collection.replace(/_/g, " ")
}

function selectionExists(doc: ProjectDoc, selection: Selection | null): boolean {
  if (!selection) return false
  const collection = doc[selection.collection] as Record<string, unknown> | undefined
  return Boolean(collection && selection.name in collection)
}

function recordHistory(
  state: CamState,
  key: string | null,
  label: string,
  changes: Partial<CamState>,
): Partial<CamState> {
  const now = Date.now()
  const coalesce = Boolean(
    key && state.historyKey === key && now - state.historyAt < HISTORY_COALESCE_MS,
  )
  const undoStack = coalesce
    ? state.undoStack
    : [
        ...state.undoStack.slice(-(HISTORY_LIMIT - 1)),
        {
          doc: cloneValue(state.doc),
          projectName: state.projectName,
          selection: state.selection,
          label,
        },
      ]
  return {
    ...changes,
    undoStack,
    redoStack: [],
    historyKey: key,
    historyAt: key ? now : 0,
  }
}

function emptyHistoryState() {
  return {
    undoStack: [] as HistoryEntry[],
    redoStack: [] as HistoryEntry[],
    historyKey: null as string | null,
    historyAt: 0,
  }
}

export function jobKindLabel(kind: string): string {
  switch (kind) {
    case "generate_toolpath":
      return "Generate toolpath"
    case "run_export":
      return "Export"
    case "simulate_toolpath":
      return "Simulate material removal"
    case "verification_report":
      return "Verification report"
    default:
      return kind.replace(/_/g, " ")
  }
}

function duplicateProjectName(name: string, existing: string[]): string {
  const base = `${name} (copy)`
  if (!existing.includes(base)) return base
  let index = 2
  while (existing.includes(`${name} (copy ${index})`)) {
    index += 1
  }
  return `${name} (copy ${index})`
}

async function downloadReportJob(projectId: string, job: Job): Promise<string> {
  const result = job.result
  const reportId = result?.report_id ?? job.id
  const fallbackName = `${result?.toolpath ?? "verification"}-verification.${result?.format ?? "html"}`
  const { blob, filename } = await apiDownloadGet(
    `/projects/${projectId}/reports/${reportId}/download`,
  )
  const actualName = filename ?? result?.filename ?? fallbackName
  triggerDownload(blob, actualName)
  return actualName
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function waitForJob(initial: Job, onUpdate: (job: Job) => void): Promise<Job> {
  if (isTerminal(initial.status)) {
    return Promise.resolve(initial)
  }
  return new Promise<Job>((resolve, reject) => {
    let settled = false
    let pollingStarted = false
    let socket: WebSocket | null = null
    const settle = (job: Job) => {
      if (settled) return
      settled = true
      socket?.close()
      resolve(job)
    }
    const fail = (error: Error) => {
      if (settled) return
      settled = true
      socket?.close()
      reject(error)
    }
    const startPolling = () => {
      if (pollingStarted || settled) return
      pollingStarted = true
      socket?.close()
      const poll = async () => {
        if (settled) return
        try {
          const job = await apiGet<Job>(`/jobs/${initial.id}`)
          onUpdate(job)
          if (isTerminal(job.status)) {
            settle(job)
            return
          }
        } catch (error) {
          fail(error instanceof Error ? error : new Error(String(error)))
          return
        }
        window.setTimeout(() => {
          void poll()
        }, 250)
      }
      void poll()
    }
    try {
      const protocol = window.location.protocol === "https:" ? "wss" : "ws"
      socket = new WebSocket(`${protocol}://${window.location.host}/api/jobs/${initial.id}/events`)
      socket.onmessage = (event: MessageEvent<string>) => {
        const job = JSON.parse(event.data) as Job
        if (!job.status) return
        onUpdate(job)
        if (isTerminal(job.status)) {
          settle(job)
        }
      }
      socket.onerror = () => startPolling()
      socket.onclose = () => {
        if (!settled) startPolling()
      }
    } catch {
      startPolling()
    }
  })
}

export const useCamStore = create<CamState>((set, get) => ({
  engineInfo: null,
  projects: [],
  bootstrapped: false,

  projectId: null,
  projectName: "",
  revision: 0,
  doc: emptyProjectDoc(),
  dirty: false,
  saving: false,
  uploadingModel: null,
  importingYaml: null,
  selection: null,
  ...emptyHistoryState(),

  assets: [],
  geometries: {},
  geometryLoading: false,
  uploadingGcode: null,
  backplots: {},
  visibleBackplot: null,
  backplotLoading: null,

  toolpathList: [],
  toolpathResults: {},
  visibleToolpath: null,

  activeJob: null,
  jobBusy: false,
  cancellingJob: false,
  jobsHistory: [],
  jobsHistoryLoading: false,
  shortcutsOpen: false,

  exportResults: {},
  fitRequest: 0,

  library: null,
  simulations: {},
  visibleSimulation: null,
  simulating: false,
  reportingFormat: null,
  ...emptyTimelineState(),

  bootstrap: async () => {
    try {
      const [engineInfo, projects, assets, library] = await Promise.all([
        apiGet<EngineInfo>("/engine/info"),
        apiGet<ProjectSummary[]>("/projects"),
        apiGet<Asset[]>("/assets"),
        apiGet<LibraryPresets>("/library"),
      ])
      set({ engineInfo, projects, assets, library, bootstrapped: true })
      const latest = projects[projects.length - 1]
      if (latest) {
        await get().openProject(latest.id)
        void get().resumeActiveJob(latest.id)
      }
    } catch (error) {
      set({ bootstrapped: true })
      toast.error(errorMessage(error))
    }
  },

  openProject: async (id) => {
    try {
      const record = await apiGet<ProjectRecord>(`/projects/${id}`)
      set({
        projectId: record.id,
        projectName: record.name,
        revision: record.revision,
        doc: { ...emptyProjectDoc(), ...record.doc },
        dirty: false,
        selection: null,
        ...emptyHistoryState(),
        jobsHistory: [],
        geometries: {},
        toolpathResults: {},
        visibleToolpath: null,
        visibleBackplot: null,
        toolpathList: [],
        exportResults: {},
        simulations: {},
        visibleSimulation: null,
        simulating: false,
        reportingFormat: null,
        ...emptyTimelineState(),
      })
      await Promise.all([
        get().loadModelGeometries(record.id, Object.keys(record.doc.models), true),
        get().refreshToolpathList(record.id),
      ])
      const state = get()
      if (state.projectId === record.id && state.toolpathList.length > 0) {
        const latest = state.toolpathList[state.toolpathList.length - 1]
        await get().loadToolpathResult(latest.name)
        await get().loadStoredSimulation(latest.name)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  createProject: async (name, template) => {
    try {
      const payload: { name?: string; template?: string } = {}
      if (name?.trim()) {
        payload.name = name.trim()
      } else if (!template) {
        payload.name = "Untitled project"
      }
      if (template) {
        payload.template = template
      }
      const record = await apiPost<ProjectRecord>("/projects", payload)
      const summary: ProjectSummary = {
        id: record.id,
        name: record.name,
        revision: record.revision,
        created_at: record.created_at,
        updated_at: record.updated_at,
      }
      set((state) => ({
        projects: [...state.projects.filter((project) => project.id !== record.id), summary],
      }))
      await get().openProject(record.id)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  duplicateProject: async () => {
    const { projectId, dirty } = get()
    if (!projectId) return false
    if (get().jobBusy) {
      toast.message("Cancel or wait for the running job first")
      return false
    }
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return false
    }
    const current = get()
    const name = duplicateProjectName(
      current.projectName || "Untitled",
      current.projects.map((project) => project.name),
    )
    try {
      const record = await apiPost<ProjectRecord>("/projects", {
        name,
        doc: current.doc,
      })
      const summary: ProjectSummary = {
        id: record.id,
        name: record.name,
        revision: record.revision,
        created_at: record.created_at,
        updated_at: record.updated_at,
      }
      set((state) => ({
        projects: [...state.projects.filter((project) => project.id !== record.id), summary],
      }))
      await get().openProject(record.id)
      toast.success(`Duplicated project as "${record.name}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  deleteProject: async (targetId) => {
    const id = targetId ?? get().projectId
    if (!id) return false
    if (get().jobBusy) {
      toast.message("Cancel or wait for the running job first")
      return false
    }
    try {
      await apiDelete(`/projects/${id}`)
      const remaining = get().projects.filter((project) => project.id !== id)
      set({ projects: remaining })
      if (get().projectId === id) {
        const next = remaining[remaining.length - 1]
        if (next) {
          await get().openProject(next.id)
        } else {
          set({
            projectId: null,
            projectName: "",
            revision: 0,
            doc: emptyProjectDoc(),
            dirty: false,
            selection: null,
            ...emptyHistoryState(),
            geometries: {},
            geometryLoading: false,
            visibleBackplot: null,
            toolpathList: [],
            toolpathResults: {},
            visibleToolpath: null,
            exportResults: {},
            simulations: {},
            visibleSimulation: null,
            simulating: false,
            reportingFormat: null,
            activeJob: null,
            jobBusy: false,
            cancellingJob: false,
            jobsHistory: [],
            ...emptyTimelineState(),
          })
        }
      }
      toast.success("Project deleted")
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  exportProjectYaml: async () => {
    const { projectId, dirty } = get()
    if (!projectId) return false
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return false
    }
    try {
      const { blob, filename } = await apiDownloadGet(`/projects/${projectId}/export-yaml`)
      const actualName = filename ?? `${get().projectName || "project"}.yaml`
      triggerDownload(blob, actualName)
      toast.success(`Project exported as ${actualName}`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  importYamlFile: async (file) => {
    set({ importingYaml: file.name })
    try {
      const record = await apiUpload<ProjectRecord>("/projects/import-yaml", file)
      const summary: ProjectSummary = {
        id: record.id,
        name: record.name,
        revision: record.revision,
        created_at: record.created_at,
        updated_at: record.updated_at,
      }
      set((state) => ({
        projects: [...state.projects.filter((project) => project.id !== record.id), summary],
      }))
      toast.success(`Imported flow: ${file.name}`)
      await get().openProject(record.id)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ importingYaml: null })
    }
  },

  setProjectName: (name) =>
    set((state) =>
      recordHistory(state, "project-name", "rename project", {
        projectName: name,
        dirty: true,
      }),
    ),

  saveProject: async (options) => {
    const { projectId, projectName, doc } = get()
    if (!projectId) return false
    const wasDirty = get().dirty
    set({ saving: true })
    try {
      const record = await apiPut<ProjectRecord>(`/projects/${projectId}`, {
        name: projectName,
        doc,
      })
      set((state) => ({
        revision: record.revision,
        dirty: false,
        saving: false,
        ...clearTimelineCaches(),
        ...(wasDirty ? { simulations: {}, visibleSimulation: null } : {}),
        projects: state.projects.map((project) =>
          project.id === record.id
            ? {
                ...project,
                name: record.name,
                revision: record.revision,
                updated_at: record.updated_at,
              }
            : project,
        ),
      }))
      if (!options?.silent) {
        toast.success("Project saved")
      }
      await get().loadModelGeometries(projectId, Object.keys(doc.models), options?.refit ?? false)
      return true
    } catch (error) {
      set({ saving: false })
      toast.error(errorMessage(error))
      return false
    }
  },

  undo: () => {
    const state = get()
    if (!state.projectId || state.jobBusy || state.saving || state.undoStack.length === 0) {
      return
    }
    const entry = state.undoStack[state.undoStack.length - 1]
    const modelsChanged = JSON.stringify(entry.doc.models) !== JSON.stringify(state.doc.models)
    const current: HistoryEntry = {
      doc: cloneValue(state.doc),
      projectName: state.projectName,
      selection: state.selection,
      label: entry.label,
    }
    set({
      doc: entry.doc,
      projectName: entry.projectName,
      selection: selectionExists(entry.doc, entry.selection) ? entry.selection : null,
      dirty: true,
      undoStack: state.undoStack.slice(0, -1),
      redoStack: [...state.redoStack.slice(-(HISTORY_LIMIT - 1)), current],
      historyKey: null,
      historyAt: 0,
      simulations: {},
      visibleSimulation: null,
      ...clearTimelineCaches(),
      ...(modelsChanged ? { geometries: {} } : {}),
    })
    if (modelsChanged) {
      void get().loadModelGeometries(state.projectId, Object.keys(entry.doc.models), true)
    }
  },

  redo: () => {
    const state = get()
    if (!state.projectId || state.jobBusy || state.saving || state.redoStack.length === 0) {
      return
    }
    const entry = state.redoStack[state.redoStack.length - 1]
    const modelsChanged = JSON.stringify(entry.doc.models) !== JSON.stringify(state.doc.models)
    const current: HistoryEntry = {
      doc: cloneValue(state.doc),
      projectName: state.projectName,
      selection: state.selection,
      label: entry.label,
    }
    set({
      doc: entry.doc,
      projectName: entry.projectName,
      selection: selectionExists(entry.doc, entry.selection) ? entry.selection : null,
      dirty: true,
      undoStack: [...state.undoStack.slice(-(HISTORY_LIMIT - 1)), current],
      redoStack: state.redoStack.slice(0, -1),
      historyKey: null,
      historyAt: 0,
      simulations: {},
      visibleSimulation: null,
      ...clearTimelineCaches(),
      ...(modelsChanged ? { geometries: {} } : {}),
    })
    if (modelsChanged) {
      void get().loadModelGeometries(state.projectId, Object.keys(entry.doc.models), true)
    }
  },

  refreshLibrary: async () => {
    try {
      set({ library: await apiGet<LibraryPresets>("/library") })
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  exportLibrary: async () => {
    try {
      const payload = await apiGet<Record<string, unknown>>("/library/export")
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      })
      triggerDownload(blob, "pycam-library.json")
      toast.success("Custom library exported")
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  importLibrary: async (file, mode = "skip") => {
    try {
      const text = await file.text()
      const parsed = JSON.parse(text) as { version?: number; items?: unknown }
      if (!parsed || !Array.isArray(parsed.items)) {
        throw new Error("Library file must contain an 'items' list")
      }
      const counts = await apiPost<{
        imported: number
        replaced: number
        renamed: number
        skipped: number
        errors: string[]
      }>("/library/import", {
        version: parsed.version ?? 1,
        mode,
        items: parsed.items,
      })
      await get().refreshLibrary()
      toast.success(
        `Library imported: ${counts.imported} added, ${counts.replaced} replaced, ` +
          `${counts.renamed} renamed, ${counts.skipped} skipped` +
          (counts.errors.length > 0 ? `, ${counts.errors.length} errors` : ""),
      )
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  createMachinePreset: async (name, preset) => {
    try {
      await apiPost("/library/machines", { name, data: preset })
      await get().refreshLibrary()
      toast.success(`Saved machine preset "${name.trim()}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  createMaterialPreset: async (name, preset) => {
    try {
      await apiPost("/library/materials", { name, data: preset })
      await get().refreshLibrary()
      toast.success(`Saved material preset "${name.trim()}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  createProcessPreset: async (name, preset) => {
    try {
      await apiPost("/library/processes", { name, data: preset })
      await get().refreshLibrary()
      toast.success(`Saved process preset "${name.trim()}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  createProjectTemplate: async (name, description = "", options) => {
    const includeModels = options?.includeModels ?? false
    let doc = get().doc
    if (!includeModels) {
      const cleaned = cloneValue(doc)
      cleaned.models = {}
      for (const task of Object.values(cleaned.tasks)) {
        task.collision_models = []
      }
      for (const bounds of Object.values(cleaned.bounds)) {
        bounds.reference_models = []
      }
      for (const stock of Object.values(cleaned.stock)) {
        stock.reference_models = []
      }
      for (const process of Object.values(cleaned.processes)) {
        process.trace_models = []
      }
      doc = cleaned
    }
    try {
      await apiPost("/library/templates", {
        name,
        description,
        notes: includeModels
          ? []
          : ["Models are not included in this template; import a model after creating the project."],
        doc,
      })
      await get().refreshLibrary()
      toast.success(`Saved project template "${name.trim()}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  deleteLibraryPreset: async (kind, id) => {
    try {
      await apiDelete(`/library/${kind}/${encodeURIComponent(id)}`)
      await get().refreshLibrary()
      toast.success(`Deleted custom preset "${id}"`)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  },

  loadJobHistory: async (projectId) => {
    const id = projectId ?? get().projectId
    if (!id) return
    set({ jobsHistoryLoading: true })
    try {
      const jobs = await apiGet<Job[]>(
        `/jobs?project_id=${encodeURIComponent(id)}&limit=100`,
      )
      set((state) => (state.projectId === id ? { jobsHistory: jobs } : {}))
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ jobsHistoryLoading: false })
    }
  },

  clearJobHistory: async () => {
    const projectId = get().projectId
    if (!projectId) return
    try {
      await apiPost<{ removed: number }>(
        `/jobs/clear?project_id=${encodeURIComponent(projectId)}`,
      )
      await get().loadJobHistory(projectId)
      toast.success("Job history cleared")
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  cancelJobById: async (jobId) => {
    const state = get()
    if (state.activeJob?.id === jobId) {
      await state.cancelActiveJob()
      await state.loadJobHistory()
      return
    }
    try {
      await apiDelete(`/jobs/${encodeURIComponent(jobId)}`)
      await get().loadJobHistory()
      toast.success("Job cancelled")
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  downloadJobReport: async (job) => {
    if (!job.project_id) return
    try {
      const filename = await downloadReportJob(job.project_id, job)
      toast.success(`Verification report downloaded (${filename})`)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  downloadJobExport: async (job) => {
    const projectId = job.project_id
    const exportName = job.result?.export
    if (!projectId || !exportName) return
    try {
      const { blob, filename } = await apiDownloadGet(
        `/projects/${projectId}/exports/${encodeURIComponent(exportName)}/download`,
      )
      const actualName = filename ?? job.result?.filename ?? exportName
      triggerDownload(blob, actualName)
      toast.success(`Downloaded ${actualName}`)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  setShortcutsOpen: (open) => set({ shortcutsOpen: open }),

  select: (collection, name) => set({ selection: { collection, name } }),
  clearSelection: () => set({ selection: null }),

  updateItem: (collection, name, item) => {
    set((state) =>
      recordHistory(state, `item:${collection}:${name}`, `edit ${collectionLabel(collection)} "${name}"`, {
        doc: withItem(state.doc, collection, name, item),
        dirty: true,
      }),
    )
  },

  addItem: (collection, item, baseName) => {
    const name = nextName(get().doc[collection], baseName)
    set((state) =>
      recordHistory(state, null, `add ${collectionLabel(collection)} "${name}"`, {
        doc: withItem(state.doc, collection, name, item),
        dirty: true,
        selection: { collection, name },
      }),
    )
    return name
  },

  removeItem: (collection, name) => {
    set((state) => {
      const selection =
        state.selection?.collection === collection && state.selection.name === name
          ? null
          : state.selection
      const geometries = { ...state.geometries }
      if (collection === "models") {
        delete geometries[name]
      }
      const simulations = { ...state.simulations }
      let visibleSimulation = state.visibleSimulation
      if (collection === "toolpaths") {
        delete simulations[name]
        if (visibleSimulation === name) {
          visibleSimulation = null
        }
      }
      const base = {
        doc: withItem(state.doc, collection, name, null),
        selection,
        geometries,
        simulations,
        visibleSimulation,
        dirty: true,
      }
      let changes: Partial<CamState> = base
      if (collection === "toolpaths") {
        changes = { ...base, ...invalidateTimelineForToolpath(state, name) }
      } else if (collection === "machines") {
        changes = { ...base, ...emptyTimelineState() }
      }
      return recordHistory(
        state,
        null,
        `remove ${collectionLabel(collection)} "${name}"`,
        changes,
      )
    })
  },

  uploadModel: async (file) => {
    set({ uploadingModel: file.name })
    try {
      const asset = await apiUpload<Asset>("/assets", file)
      set((state) => ({ assets: [...state.assets, asset] }))
      if (!get().projectId) {
        toast.error("Create or open a project first")
        return
      }
      const base =
        file.name
          .replace(/\.[^.]+$/, "")
          .replace(/[^A-Za-z0-9_-]+/g, "_")
          .toLowerCase() || "model"
      const hadModels = Object.keys(get().doc.models).length > 0
      const modelName = get().addItem(
        "models",
        { source: { type: "asset", asset_id: asset.id }, transformations: [] },
        base,
      )
      let boundCount = 0
      if (!hadModels) {
        const tasks = { ...get().doc.tasks }
        let changed = false
        for (const [taskName, task] of Object.entries(tasks)) {
          // Template tasks start with an empty collision model list and bind to
          // the first imported model.
          if (task.collision_models.length === 0) {
            tasks[taskName] = { ...task, collision_models: [modelName] }
            changed = true
            boundCount += 1
          }
        }
        if (changed) {
          set({ doc: { ...get().doc, tasks }, dirty: true })
        }
      }
      const saved = await get().saveProject({ silent: true, refit: true })
      if (saved) {
        if (boundCount > 0) {
          toast.success(
            `Imported ${file.name} (bound ${boundCount} task${boundCount === 1 ? "" : "s"})`,
          )
        } else {
          toast.success(`Imported ${file.name}`)
        }
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ uploadingModel: null })
    }
  },

  uploadGCode: async (file) => {
    set({ uploadingGcode: file.name })
    try {
      const asset = await apiUpload<Asset>("/assets", file)
      set((state) => ({ assets: [...state.assets, asset] }))
      toast.success(`Imported G-code: ${file.name}`)
      await get().showBackplot(asset.id)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ uploadingGcode: null })
    }
  },

  showBackplot: async (assetId) => {
    const cached = get().backplots[assetId]
    if (cached) {
      set((state) => ({
        visibleBackplot: assetId,
        visibleToolpath: null,
        visibleSimulation: null,
        selection: null,
        fitRequest: state.fitRequest + 1,
      }))
      return
    }
    if (get().backplotLoading === assetId) return
    set({ backplotLoading: assetId })
    try {
      const result = await apiGetNegotiated<GCodeBackplot>(
        `/assets/${assetId}/backplot`,
        BINARY_MEDIA_TYPE,
        decodeBackplotBinary,
      )
      set((state) => ({
        backplots: { ...state.backplots, [assetId]: result },
        visibleBackplot: assetId,
        visibleToolpath: null,
        visibleSimulation: null,
        selection: null,
        backplotLoading: state.backplotLoading === assetId ? null : state.backplotLoading,
        fitRequest: state.fitRequest + 1,
      }))
    } catch (error) {
      set((state) => ({
        backplotLoading: state.backplotLoading === assetId ? null : state.backplotLoading,
      }))
      toast.error(errorMessage(error))
    }
  },

  clearVisibleBackplot: () => set({ visibleBackplot: null }),

  loadModelGeometries: async (projectId, modelNames, refit = true) => {
    set({ geometryLoading: true })
    const entries = await Promise.all(
      modelNames.map(async (name) => {
        try {
          const geometry = await apiGetNegotiated<GeometryPayload | GeometryJson>(
            `/projects/${projectId}/models/${encodeURIComponent(name)}/geometry`,
            BINARY_MEDIA_TYPE,
            decodeGeometryBinary,
          )
          return [name, normalizeGeometry(geometry)] as const
        } catch {
          return null
        }
      }),
    )
    const results: Record<string, GeometryPayload> = {}
    for (const entry of entries) {
      if (entry) {
        results[entry[0]] = entry[1]
      }
    }
    set((state) => {
      if (state.projectId !== projectId) {
        return { geometryLoading: false }
      }
      return {
        geometries: { ...state.geometries, ...results },
        geometryLoading: false,
        fitRequest: refit ? state.fitRequest + 1 : state.fitRequest,
      }
    })
  },

  refreshToolpathList: async (projectId) => {
    try {
      const list = await apiGet<ToolpathResultSummary[]>(`/projects/${projectId}/toolpaths`)
      set((state) => (state.projectId === projectId ? { toolpathList: list } : {}))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  loadToolpathResult: async (name) => {
    const { projectId } = get()
    if (!projectId) return
    try {
      const result = await apiGetNegotiated<ToolpathResult>(
        `/projects/${projectId}/toolpaths/${encodeURIComponent(name)}/result`,
        BINARY_MEDIA_TYPE,
        decodeToolpathBinary,
      )
      set((state) => ({
        toolpathResults: { ...state.toolpathResults, [name]: result },
        visibleToolpath: name,
        visibleBackplot: null,
        fitRequest: state.fitRequest + 1,
      }))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  clearVisibleToolpath: () => set({ visibleToolpath: null }),

  generateToolpath: async (name) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ jobBusy: true })
    try {
      const job = await apiPost<Job>(
        `/projects/${projectId}/toolpaths/${encodeURIComponent(name)}/generate`,
      )
      set({ activeJob: job })
      const finalJob = await waitForJob(job, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        const resultName = finalJob.result?.toolpath ?? name
        toast.success(`Toolpath "${resultName}" generated`)
        set((state) => {
          const simulations = { ...state.simulations }
          delete simulations[resultName]
          return {
            simulations,
            visibleSimulation:
              state.visibleSimulation === resultName ? null : state.visibleSimulation,
            ...invalidateTimelineForToolpath(state, resultName),
          }
        })
        await get().refreshToolpathList(projectId)
        await get().loadToolpathResult(resultName)
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Toolpath generation failed")
      } else if (finalJob.status === "cancelled") {
        toast.message("Toolpath generation cancelled")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false, cancellingJob: false })
    }
  },

  generateTask: async (taskName, resultName) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ jobBusy: true })
    try {
      const query = resultName ? `?result_name=${encodeURIComponent(resultName)}` : ""
      const job = await apiPost<Job>(
        `/projects/${projectId}/tasks/${encodeURIComponent(taskName)}/generate${query}`,
      )
      set({ activeJob: job })
      const finalJob = await waitForJob(job, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        const name = finalJob.result?.toolpath ?? resultName ?? taskName
        toast.success(`Toolpath "${name}" generated`)
        set((state) => {
          const simulations = { ...state.simulations }
          delete simulations[name]
          return {
            simulations,
            visibleSimulation: state.visibleSimulation === name ? null : state.visibleSimulation,
            ...invalidateTimelineForToolpath(state, name),
          }
        })
        await get().refreshToolpathList(projectId)
        await get().loadToolpathResult(name)
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Toolpath generation failed")
      } else if (finalJob.status === "cancelled") {
        toast.message("Toolpath generation cancelled")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false, cancellingJob: false })
    }
  },

  runExport: async (name) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ jobBusy: true })
    try {
      const job = await apiPost<Job>(
        `/projects/${projectId}/exports/${encodeURIComponent(name)}/run`,
      )
      set({ activeJob: job })
      const finalJob = await waitForJob(job, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        const filename = finalJob.result?.filename ?? `${name}.ngc`
        const size = finalJob.result?.size ?? 0
        set((state) => ({ exportResults: { ...state.exportResults, [name]: { filename, size } } }))
        toast.success(`Export "${filename}" ready to download`)
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Export failed")
      } else if (finalJob.status === "cancelled") {
        toast.message("Export cancelled")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false, cancellingJob: false })
    }
  },

  cancelActiveJob: async () => {
    const job = get().activeJob
    if (!job || isTerminal(job.status) || get().cancellingJob) return
    set({ cancellingJob: true })
    try {
      const cancelled = await apiDelete<Job>(`/jobs/${job.id}`)
      // The job watcher may already have resolved and cleared activeJob while
      // the DELETE request was in flight; never resurrect a terminal job.
      set((state) =>
        state.activeJob?.id === job.id && !isTerminal(state.activeJob.status)
          ? { activeJob: cancelled }
          : {},
      )
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ cancellingJob: false })
    }
  },

  resumeActiveJob: async (projectId) => {
    if (get().jobBusy) return
    try {
      const jobs = await apiGet<Job[]>(`/jobs?project_id=${encodeURIComponent(projectId)}`)
      const active = jobs.find((job) => !isTerminal(job.status))
      if (!active) return
      set({
        activeJob: active,
        jobBusy: true,
        simulating: active.kind === "simulate_toolpath",
      })
      const finalJob = await waitForJob(active, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        if (finalJob.kind === "simulate_toolpath") {
          const toolpathName = finalJob.result?.toolpath
          if (toolpathName && get().projectId === projectId) {
            const result = await get().loadStoredSimulation(toolpathName, { show: true })
            if (result) {
              const verdict = result.verification.passed ? "verification passed" : "review required"
              toast.success(`Simulation of "${toolpathName}" finished (${verdict})`)
            } else {
              toast.error("Simulation result is no longer available")
            }
          }
        } else if (finalJob.kind === "verification_report") {
          try {
            const filename = await downloadReportJob(projectId, finalJob)
            toast.success(`Verification report downloaded (${filename})`)
          } catch (error) {
            toast.error(errorMessage(error))
          }
        } else if (finalJob.kind === "run_export") {
          const exportName = finalJob.result?.export
          if (exportName) {
            const filename = finalJob.result?.filename ?? `${exportName}.ngc`
            const size = finalJob.result?.size ?? 0
            set((state) => ({
              exportResults: { ...state.exportResults, [exportName]: { filename, size } },
            }))
            toast.success(`Export "${filename}" ready to download`)
          }
        } else {
          const toolpathName = finalJob.result?.toolpath
          if (toolpathName) {
            toast.success(`Toolpath "${toolpathName}" generated`)
            set((state) => {
              const simulations = { ...state.simulations }
              delete simulations[toolpathName]
              return {
                simulations,
                visibleSimulation:
                  state.visibleSimulation === toolpathName ? null : state.visibleSimulation,
                ...invalidateTimelineForToolpath(state, toolpathName),
              }
            })
            await get().refreshToolpathList(projectId)
            if (get().projectId === projectId) {
              await get().loadToolpathResult(toolpathName)
            }
          }
        }
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? `${jobKindLabel(finalJob.kind)} failed`)
      } else if (finalJob.status === "cancelled") {
        toast.message(`${jobKindLabel(finalJob.kind)} cancelled`)
      }
    } catch {
      // A lost connection should not break workspace bootstrap.
    } finally {
      set({
        activeJob: null,
        jobBusy: false,
        cancellingJob: false,
        simulating: false,
        reportingFormat: null,
      })
    }
  },

  requestFit: () => set((state) => ({ fitRequest: state.fitRequest + 1 })),

  loadStoredSimulation: async (toolpathName, options) => {
    const projectId = get().projectId
    if (!projectId) return null
    try {
      const result = await apiGetNegotiated<SimulationResult | undefined>(
        `/projects/${projectId}/toolpaths/${encodeURIComponent(toolpathName)}/simulation`,
        BINARY_MEDIA_TYPE,
        decodeSimulationBinary,
      )
      if (!result) return null
      set((state) => {
        if (state.projectId !== projectId) return {}
        return {
          simulations: { ...state.simulations, [toolpathName]: result },
          ...(options?.show
            ? {
                visibleSimulation: toolpathName,
                visibleBackplot: null,
                fitRequest: state.fitRequest + 1,
              }
            : {}),
        }
      })
      return result
    } catch {
      return null
    }
  },

  simulateToolpath: async (toolpathName, stockName, options) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (get().jobBusy) {
      toast.message("Cancel or wait for the running job first")
      return
    }
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ simulating: true, jobBusy: true })
    try {
      const job = await apiPost<Job>(`/projects/${projectId}/simulate?async=true`, {
        toolpath: toolpathName,
        stock: stockName,
        resolution: options?.resolution ?? null,
        tolerance: options?.tolerance ?? null,
      })
      set({ activeJob: job })
      const finalJob = await waitForJob(job, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        const result = await get().loadStoredSimulation(toolpathName, { show: true })
        if (result) {
          const verdict = result.verification.passed ? "verification passed" : "review required"
          toast.success(`Simulation of "${toolpathName}" finished (${verdict})`)
        } else {
          toast.error("Simulation finished but its result could not be loaded")
        }
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Simulation failed")
      } else if (finalJob.status === "cancelled") {
        toast.message("Simulation cancelled")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ simulating: false, activeJob: null, jobBusy: false, cancellingJob: false })
    }
  },

  downloadVerificationReport: async (toolpathName, stockName, options, format = "html") => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (get().jobBusy) {
      toast.message("Cancel or wait for the running job first")
      return
    }
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ reportingFormat: format, jobBusy: true })
    try {
      const job = await apiPost<Job>(
        `/projects/${projectId}/reports/verification?format=${format}&async=true`,
        {
          toolpath: toolpathName,
          stock: stockName,
          resolution: options?.resolution ?? null,
          tolerance: options?.tolerance ?? null,
        },
      )
      set({ activeJob: job })
      const finalJob = await waitForJob(job, (update) => set({ activeJob: update }))
      if (finalJob.status === "completed") {
        try {
          const filename = await downloadReportJob(projectId, finalJob)
          toast.success(`Verification report downloaded (${filename})`)
        } catch (error) {
          toast.error(errorMessage(error))
        }
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Verification report failed")
      } else if (finalJob.status === "cancelled") {
        toast.message("Verification report cancelled")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({
        reportingFormat: null,
        activeJob: null,
        jobBusy: false,
        cancellingJob: false,
      })
    }
  },

  showSimulation: (name) => {
    set((state) =>
      state.simulations[name]
        ? { visibleSimulation: name, visibleBackplot: null, fitRequest: state.fitRequest + 1 }
        : {},
    )
  },

  clearVisibleSimulation: () => set({ visibleSimulation: null }),

  loadTimeline: async (toolpathName, machine) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    const selection =
      machine === undefined ? (get().timelineMachines[toolpathName] ?? null) : machine
    const key = timelineCacheKey(toolpathName, selection)
    if (get().timelines[key]) {
      if (get().timelineErrorKey === key) {
        set({ timelineErrorKey: null })
      }
      return
    }
    if (get().timelineLoadingKey === key) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ timelineLoadingKey: key })
    try {
      const result = await apiPost<TimelineResult>(`/projects/${projectId}/timeline`, {
        toolpath: toolpathName,
        machine: selection,
      })
      set((state) => ({
        timelines: { ...state.timelines, [key]: result },
        timelineLoadingKey: state.timelineLoadingKey === key ? null : state.timelineLoadingKey,
        timelineErrorKey: state.timelineErrorKey === key ? null : state.timelineErrorKey,
      }))
    } catch (error) {
      set((state) => ({
        timelineLoadingKey: state.timelineLoadingKey === key ? null : state.timelineLoadingKey,
        timelineErrorKey: key,
      }))
      toast.error(errorMessage(error))
    }
  },

  setTimelineMachine: async (toolpathName, machine) => {
    set((state) => ({
      timelineMachines: { ...state.timelineMachines, [toolpathName]: machine },
      timelineErrorKey: null,
    }))
    await get().loadTimeline(toolpathName, machine)
  },

  compareTimelines: async (toolpathName) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    try {
      const comparison = await apiPost<TimelineComparison>(
        `/projects/${projectId}/timeline/compare`,
        { toolpath: toolpathName },
      )
      set((state) => ({
        comparisons: { ...state.comparisons, [toolpathName]: comparison },
      }))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },
}))