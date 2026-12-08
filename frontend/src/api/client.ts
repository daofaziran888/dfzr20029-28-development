/** 统一请求封装：拼后端地址、抛可读错误，并区分「网络不可达」与「业务接口返回错误状态」。 */
const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export type ApiErrorKind = 'network' | 'http' | 'parse'

export class ApiRequestError extends Error {
  kind: ApiErrorKind
  status: number | null
  url: string

  constructor(message: string, options: { kind: ApiErrorKind; status?: number | null; url: string }) {
    super(message)
    this.name = 'ApiRequestError'
    this.kind = options.kind
    this.status = options.status ?? null
    this.url = options.url
  }
}

export function request(path: string, init?: RequestInit): Promise<Response> {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`
  return fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  }).catch((error: unknown) => {
    const detail = error instanceof Error ? error.message : '请求未送达'
    // fetch 只有在网络层失败（断网、连接被拒、请求被中断）时才 reject。
    throw new ApiRequestError(`业务接口无法连接：${detail}`, { kind: 'network', url })
  })
}

export async function fetchJson<T>(path: string): Promise<T> {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`
  const response = await request(path)
  if (!response.ok) {
    throw new ApiRequestError(`业务接口返回 ${response.status}，数据未更新`, {
      kind: 'http',
      status: response.status,
      url,
    })
  }
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiRequestError('业务接口返回了无法解析的内容', { kind: 'parse', status: response.status, url })
  }
}

/** 把任意异常归一化成值班员可读、且带故障类别标记的信息。 */
export function describeApiError(error: unknown): { message: string; kind: ApiErrorKind | 'unknown'; status: number | null } {
  if (error instanceof ApiRequestError) {
    return { message: error.message, kind: error.kind, status: error.status }
  }
  return {
    message: error instanceof Error ? error.message : '业务数据读取失败',
    kind: 'unknown',
    status: null,
  }
}
