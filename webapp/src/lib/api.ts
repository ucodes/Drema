import { getInitData } from './telegram'

export class ApiError extends Error {
  status: number
  code?: string
  constructor(status: number, message: string, code?: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

function headers(json = true): HeadersInit {
  const h: Record<string, string> = {}
  const init = getInitData()
  if (init) h['Authorization'] = `tma ${init}`
  if (json) h['Content-Type'] = 'application/json'
  return h
}

async function handle<T>(res: Response): Promise<T> {
  if (res.ok) {
    const ct = res.headers.get('content-type') || ''
    return (ct.includes('application/json') ? res.json() : (res.blob() as unknown)) as Promise<T>
  }
  let message = `Ошибка ${res.status}`
  let code: string | undefined
  try {
    const body = await res.json()
    const d = body.detail
    if (typeof d === 'string') message = d
    else if (d?.message) {
      message = d.message
      code = d.code
    }
  } catch {
    /* noop */
  }
  throw new ApiError(res.status, message, code)
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'),
    headers: headers(),
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  })
  return handle<T>(res)
}

export async function upload<T = any>(path: string, files: Record<string, File>, method = 'POST'): Promise<T> {
  const fd = new FormData()
  for (const [name, file] of Object.entries(files)) fd.append(name, file)
  const res = await fetch(`/api${path}`, { method, headers: headers(false), body: fd })
  return handle<T>(res)
}

export async function fetchBlob(path: string): Promise<Blob> {
  const res = await fetch(`/api${path}`, { headers: headers(false) })
  if (!res.ok) throw new ApiError(res.status, 'not found')
  return res.blob()
}

export const isPremiumError = (e: unknown) => e instanceof ApiError && e.status === 402
