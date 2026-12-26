import { create } from "zustand"
import { toast } from "sonner"

import { apiGet, apiPost, apiPut, apiUpload, errorMessage } from "@/api/client"
import type {
  AnyCollectionItem,
  Asset,
  CollectionKey,
  EngineInfo,
  GeometryPayload,
  Job,
  JobStatus,
  LibraryPresets,
  ProjectDoc,
  ProjectRecord,
  ProjectSummary,
  SimulationResult,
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
  selection: Selection | null

  assets: Asset[]
  geometries: Record<string, GeometryPayload>
  geometryLoading: boolean

  toolpathList: ToolpathResultSummary[]
  toolpathResults: Record<string, ToolpathResult>
  visibleToolpath: string | null

  activeJob: Job | null
  jobBusy: boolean

  exportResults: Record<string, ExportResultInfo>
  fitRequest: number

  library: LibraryPresets | null
  simulations: Record<string, SimulationResult>
  visibleSimulation: string | null
  simulating: boolean

  bootstrap: () => Promise<void>
  openProject: (id: string) => Promise<void>
  createProject: (name?: string) => Promise<void>
  importYamlFile: (file: File) => Promise<void>
  setProjectName: (name: string) => void
  saveProject: (options?: { silent?: boolean; refit?: boolean }) => Promise<boolean>
  select: (collection: CollectionKey, name: string) => void
  clearSelection: () => void
  updateItem: (collection: CollectionKey, name: string, item: AnyCollectionItem) => void
  addItem: (collection: CollectionKey, item: AnyCollectionItem, baseName: string) => string
  removeItem: (collection: CollectionKey, name: string) => void
  uploadModel: (file: File) => Promise<void>
  loadModelGeometries: (projectId: string, modelNames: string[], refit?: boolean) => Promise<void>
  refreshToolpathList: (projectId: string) => Promise<void>
  loadToolpathResult: (name: string) => Promise<void>
  clearVisibleToolpath: () => void
  generateToolpath: (name: string) => Promise<void>
  generateTask: (taskName: string, resultName?: string) => Promise<void>
  runExport: (name: string) => Promise<void>
  requestFit: () => void
  simulateToolpath: (
    toolpathName: string,
    stockName: string,
    options?: { resolution?: number | null; tolerance?: number | null },
  ) => Promise<void>
  showSimulation: (name: string) => void
  clearVisibleSimulation: () => void
}

export function emptyProjectDoc(): ProjectDoc {
  return {
    models: {},
    tools: {},
    processes: {},
    bounds: {},
    tasks: {},
    toolpaths: {},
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
  selection: null,

  assets: [],
  geometries: {},
  geometryLoading: false,

  toolpathList: [],
  toolpathResults: {},
  visibleToolpath: null,

  activeJob: null,
  jobBusy: false,

  exportResults: {},
  fitRequest: 0,

  library: null,
  simulations: {},
  visibleSimulation: null,
  simulating: false,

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
        doc: record.doc,
        dirty: false,
        selection: null,
        geometries: {},
        toolpathResults: {},
        visibleToolpath: null,
        toolpathList: [],
        exportResults: {},
        simulations: {},
        visibleSimulation: null,
        simulating: false,
      })
      await Promise.all([
        get().loadModelGeometries(record.id, Object.keys(record.doc.models), true),
        get().refreshToolpathList(record.id),
      ])
      const state = get()
      if (state.projectId === record.id && state.toolpathList.length > 0) {
        const latest = state.toolpathList[state.toolpathList.length - 1]
        await get().loadToolpathResult(latest.name)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  createProject: async (name) => {
    try {
      const record = await apiPost<ProjectRecord>("/projects", {
        name: name ?? "Untitled project",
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
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  importYamlFile: async (file) => {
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
    }
  },

  setProjectName: (name) => set({ projectName: name, dirty: true }),

  saveProject: async (options) => {
    const { projectId, projectName, doc } = get()
    if (!projectId) return false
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

  select: (collection, name) => set({ selection: { collection, name } }),
  clearSelection: () => set({ selection: null }),

  updateItem: (collection, name, item) => {
    set((state) => ({ doc: withItem(state.doc, collection, name, item), dirty: true }))
  },

  addItem: (collection, item, baseName) => {
    const name = nextName(get().doc[collection], baseName)
    set((state) => ({
      doc: withItem(state.doc, collection, name, item),
      dirty: true,
      selection: { collection, name },
    }))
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
      return {
        doc: withItem(state.doc, collection, name, null),
        selection,
        geometries,
        simulations,
        visibleSimulation,
        dirty: true,
      }
    })
  },

  uploadModel: async (file) => {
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
      get().addItem(
        "models",
        { source: { type: "asset", asset_id: asset.id }, transformations: [] },
        base,
      )
      const saved = await get().saveProject({ silent: true, refit: true })
      if (saved) {
        toast.success(`Imported ${file.name}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    }
  },

  loadModelGeometries: async (projectId, modelNames, refit = true) => {
    set({ geometryLoading: true })
    const entries = await Promise.all(
      modelNames.map(async (name) => {
        try {
          const geometry = await apiGet<GeometryPayload>(
            `/projects/${projectId}/models/${encodeURIComponent(name)}/geometry`,
          )
          return [name, geometry] as const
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
      const result = await apiGet<ToolpathResult>(
        `/projects/${projectId}/toolpaths/${encodeURIComponent(name)}/result`,
      )
      set((state) => ({
        toolpathResults: { ...state.toolpathResults, [name]: result },
        visibleToolpath: name,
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
          }
        })
        await get().refreshToolpathList(projectId)
        await get().loadToolpathResult(resultName)
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Toolpath generation failed")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false })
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
          }
        })
        await get().refreshToolpathList(projectId)
        await get().loadToolpathResult(name)
      } else if (finalJob.status === "failed") {
        toast.error(finalJob.error ?? "Toolpath generation failed")
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false })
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
      } else {
        toast.message(`Job ${finalJob.status}`)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      set({ activeJob: null, jobBusy: false })
    }
  },

  requestFit: () => set((state) => ({ fitRequest: state.fitRequest + 1 })),

  simulateToolpath: async (toolpathName, stockName, options) => {
    const { projectId, dirty } = get()
    if (!projectId) return
    if (dirty) {
      const saved = await get().saveProject({ silent: true })
      if (!saved) return
    }
    set({ simulating: true })
    try {
      const result = await apiPost<SimulationResult>(`/projects/${projectId}/simulate`, {
        toolpath: toolpathName,
        stock: stockName,
        resolution: options?.resolution ?? null,
        tolerance: options?.tolerance ?? null,
      })
      set((state) => ({
        simulations: { ...state.simulations, [toolpathName]: result },
        visibleSimulation: toolpathName,
        simulating: false,
        fitRequest: state.fitRequest + 1,
      }))
      const verdict = result.verification.passed ? "verification passed" : "review required"
      toast.success(`Simulation of "${toolpathName}" finished (${verdict})`)
    } catch (error) {
      set({ simulating: false })
      toast.error(errorMessage(error))
    }
  },

  showSimulation: (name) => {
    set((state) =>
      state.simulations[name]
        ? { visibleSimulation: name, fitRequest: state.fitRequest + 1 }
        : {},
    )
  },

  clearVisibleSimulation: () => set({ visibleSimulation: null }),
}))