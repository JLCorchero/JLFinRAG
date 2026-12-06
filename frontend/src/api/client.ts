import type { AblationRow, FinRAGResponse, HealthResponse, QueryRequest } from "./types"

export type ApiError =
  | { kind: "validation"; detail: unknown }
  | { kind: "unavailable"; message: string }
  | { kind: "network" }
  | { kind: "aborted" }
  | { kind: "unexpected"; status: number }

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError }

export type FetchOptions = { signal?: AbortSignal; fetchImpl?: typeof fetch }

const unexpectedResult = <T>(): ApiResult<T> => ({
  ok: false,
  error: { kind: "unexpected", status: 501 },
})

export async function queryFinRAG(
  _req: QueryRequest,
  _opts?: FetchOptions,
): Promise<ApiResult<FinRAGResponse>> {
  return unexpectedResult()
}

export async function getHealth(_opts?: FetchOptions): Promise<ApiResult<HealthResponse>> {
  return unexpectedResult()
}

export async function getEvalSummary(_opts?: FetchOptions): Promise<ApiResult<AblationRow[]>> {
  return unexpectedResult()
}
