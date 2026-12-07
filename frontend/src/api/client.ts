import type { AblationRow, FinRAGResponse, HealthResponse, QueryRequest } from "./types"

export type ApiError =
  | { kind: "validation"; detail: unknown }
  | { kind: "unavailable"; message: string }
  | { kind: "rate_limited"; retryAfterS: number }
  | { kind: "network" }
  | { kind: "aborted" }
  | { kind: "unexpected"; status: number }

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError }

export type FetchOptions = { signal?: AbortSignal; fetchImpl?: typeof fetch }

type RequestOptions = FetchOptions & { method: "GET" | "POST"; body?: string }

function isAbortError(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    "name" in error &&
    error.name === "AbortError"
  )
}

function retryAfterFromPayload(payload: unknown): number | undefined {
  if (typeof payload !== "object" || payload === null || Array.isArray(payload)) return undefined
  const record = payload as Record<string, unknown>
  if (
    Object.keys(record).length !== 2 ||
    typeof record.detail !== "string" ||
    record.detail.trim().length === 0 ||
    typeof record.retry_after_s !== "number" ||
    !Number.isSafeInteger(record.retry_after_s) ||
    record.retry_after_s < 1
  ) {
    return undefined
  }
  return record.retry_after_s
}

function retryAfterFromHeader(response: Response): number | undefined {
  const header = response.headers.get("Retry-After")
  if (header === null || !/^\d+$/.test(header.trim())) return undefined
  const seconds = Number(header)
  return Number.isSafeInteger(seconds) && seconds >= 1 ? seconds : undefined
}

async function requestJson<T>(path: string, opts: RequestOptions): Promise<ApiResult<T>> {
  let response: Response
  try {
    const fetchImpl = opts.fetchImpl ?? fetch
    response = await fetchImpl(path, {
      method: opts.method,
      ...(opts.method === "POST"
        ? { headers: { "content-type": "application/json" }, body: opts.body }
        : {}),
      signal: opts.signal,
    })
  } catch (error) {
    return {
      ok: false,
      error: opts.signal?.aborted || isAbortError(error) ? { kind: "aborted" } : { kind: "network" },
    }
  }

  if (response.status === 429) {
    let payload: unknown
    try {
      payload = await response.json()
    } catch {
      payload = undefined
    }
    const retryAfterS =
      retryAfterFromPayload(payload) ?? retryAfterFromHeader(response) ?? 60
    return { ok: false, error: { kind: "rate_limited", retryAfterS } }
  }

  if (response.status !== 200 && response.status !== 422 && response.status !== 503) {
    return { ok: false, error: { kind: "unexpected", status: response.status } }
  }

  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    return { ok: false, error: { kind: "unexpected", status: response.status } }
  }

  if (response.status === 422) {
    const detail =
      typeof payload === "object" && payload !== null && "detail" in payload
        ? payload.detail
        : undefined
    return { ok: false, error: { kind: "validation", detail } }
  }

  if (response.status === 503) {
    const message =
      typeof payload === "object" && payload !== null && "detail" in payload
        ? payload.detail
        : undefined
    if (typeof message !== "string") {
      return { ok: false, error: { kind: "unexpected", status: response.status } }
    }
    return { ok: false, error: { kind: "unavailable", message } }
  }

  return { ok: true, data: payload as T }
}

export function queryFinRAG(
  req: QueryRequest,
  opts: FetchOptions = {},
): Promise<ApiResult<FinRAGResponse>> {
  return requestJson<FinRAGResponse>("/api/query", {
    ...opts,
    method: "POST",
    body: JSON.stringify(req),
  })
}

export function getHealth(opts: FetchOptions = {}): Promise<ApiResult<HealthResponse>> {
  return requestJson<HealthResponse>("/api/health", { ...opts, method: "GET" })
}

export function getEvalSummary(opts: FetchOptions = {}): Promise<ApiResult<AblationRow[]>> {
  return requestJson<AblationRow[]>("/api/eval/summary", { ...opts, method: "GET" })
}
