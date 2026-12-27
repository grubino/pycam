// Thin fetch wrapper around the FastAPI backend (/api).

const API_BASE = "/api"

export const BACKEND_UNREACHABLE_EVENT = "pycam:backend-unreachable"
export const BACKEND_REACHABLE_EVENT = "pycam:backend-reachable"

function notifyConnection(online: boolean) {
  if (typeof window === "undefined") return
  window.dispatchEvent(new Event(online ? BACKEND_REACHABLE_EVENT : BACKEND_UNREACHABLE_EVENT))
}

async function apiFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  try {
    const response = await fetch(input, init)
    notifyConnection(true)
    return response
  } catch (error) {
    notifyConnection(false)
    throw error
  }
}

async function responseError(response: Response): Promise<Error> {
  let detail = `${response.status} ${response.statusText}`
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === "string") {
      detail = body.detail
    } else if (body.detail !== undefined) {
      detail = JSON.stringify(body.detail)
    }
  } catch {
    // ignore non-JSON error bodies
  }
  return new Error(detail)
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    throw await responseError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

export async function apiGet<T>(path: string): Promise<T> {
  return parseResponse<T>(await apiFetch(API_BASE + path))
}

export async function apiGetNegotiated<T>(
  path: string,
  mediaType: string,
  decodeBinary: (data: ArrayBuffer) => T,
): Promise<T> {
  const response = await apiFetch(API_BASE + path, { headers: { Accept: mediaType } })
  if (!response.ok) {
    throw await responseError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  const contentType = (response.headers.get("content-type") ?? "").toLowerCase()
  if (contentType.startsWith(mediaType.toLowerCase())) {
    return decodeBinary(await response.arrayBuffer())
  }
  return (await response.json()) as T
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const response = await apiFetch(API_BASE + path, {
    method: "POST",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  return parseResponse<T>(response)
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  const response = await apiFetch(API_BASE + path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  return parseResponse<T>(response)
}

export async function apiDelete<T = void>(path: string): Promise<T> {
  return parseResponse<T>(await apiFetch(API_BASE + path, { method: "DELETE" }))
}

export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData()
  form.append("file", file)
  return parseResponse<T>(await apiFetch(API_BASE + path, { method: "POST", body: form }))
}

export interface DownloadedFile {
  blob: Blob
  filename: string | null
}

function filenameFromDisposition(disposition: string | null): string | null {
  if (!disposition) return null
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition)
  const raw = match ? (match[1] ?? match[2]) : null
  if (!raw) return null
  try {
    return decodeURIComponent(raw.trim())
  } catch {
    return raw.trim()
  }
}

export async function apiDownloadGet(path: string): Promise<DownloadedFile> {
  const response = await apiFetch(API_BASE + path)
  if (!response.ok) {
    throw await responseError(response)
  }
  return {
    blob: await response.blob(),
    filename: filenameFromDisposition(response.headers.get("Content-Disposition")),
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message
  }
  return String(error)
}
