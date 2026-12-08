import type { ApiError } from "@/api/client"
import type { AbstentionReason, FinRAGResponse } from "@/api/types"

export type LoadingStage = "retrieval" | "rerank" | "llm" | "verifier"

export const LOADING_STAGES: ReadonlyArray<{
  stage: LoadingStage
  fromMs: number
  toMs: number | null
}> = [
  { stage: "retrieval", fromMs: 0, toMs: 3000 },
  { stage: "rerank", fromMs: 3000, toMs: 20000 },
  { stage: "llm", fromMs: 20000, toMs: 23000 },
  { stage: "verifier", fromMs: 23000, toMs: null },
]

export const STAGE_LABELS: Record<LoadingStage, string> = {
  retrieval: "Buscando en el corpus…",
  rerank: "Reranker local en CPU (~18 s)…",
  llm: "Generando respuesta…",
  verifier: "Verificando citas…",
}

export const ABSTENTION_LABELS: Record<AbstentionReason, string> = {
  low_retrieval_score: "No hay evidencia suficiente en el corpus (puntuación por debajo de τ)",
  citation_verification_failed: "No se pudo verificar que las citas respalden la respuesta",
  llm_declined: "El modelo no pudo responder con la evidencia disponible",
  provider_error: "No fue posible consultar los proveedores de generación",
}

export type QueryState =
  | { kind: "idle" }
  | { kind: "loading"; requestSeq: number; query: string; startedAt: number; stage: LoadingStage }
  | { kind: "answered"; response: FinRAGResponse; recorded?: { recordedAt: string } }
  | {
      kind: "abstained"
      response: FinRAGResponse
      reason: AbstentionReason
      recorded?: { recordedAt: string }
    }
  | {
      kind: "error"
      error: ApiError
      query: string
      retryAfterS?: number
      retryAt?: number
    }

export type QueryEvent =
  | { type: "SUBMIT"; query: string; now: number }
  | { type: "TICK"; now: number }
  | { type: "SUCCESS"; requestSeq: number; response: FinRAGResponse }
  | { type: "FAILURE"; requestSeq: number; error: ApiError; now?: number }
  | { type: "SHOW_RECORDED"; response: FinRAGResponse; recordedAt: string }
  | { type: "PRELOAD"; response: FinRAGResponse; recordedAt: string }
  | { type: "RESET" }

export const initialQueryState: QueryState = { kind: "idle" }

export function stageForElapsed(elapsedMs: number): LoadingStage {
  if (elapsedMs >= 23000) return "verifier"
  if (elapsedMs >= 20000) return "llm"
  if (elapsedMs >= 3000) return "rerank"
  return "retrieval"
}

export function queryStateReducer(state: QueryState, event: QueryEvent): QueryState {
  switch (event.type) {
    case "SUBMIT": {
      if (!event.query.trim()) return state
      const requestSeq = state.kind === "loading" ? state.requestSeq + 1 : 1
      return {
        kind: "loading",
        requestSeq,
        query: event.query,
        startedAt: event.now,
        stage: "retrieval",
      }
    }
    case "TICK": {
      if (state.kind !== "loading") return state
      const elapsedMs = Math.max(0, event.now - state.startedAt)
      const candidate = stageForElapsed(elapsedMs)
      const order: LoadingStage[] = ["retrieval", "rerank", "llm", "verifier"]
      const stage = order.indexOf(candidate) > order.indexOf(state.stage) ? candidate : state.stage
      return stage === state.stage ? state : { ...state, stage }
    }
    case "SUCCESS": {
      if (state.kind !== "loading" || event.requestSeq !== state.requestSeq) return state
      if (event.response.status === "answered") {
        return { kind: "answered", response: event.response }
      }
      const reason = event.response.abstention_reason
      if (reason === undefined || reason === null) {
        return {
          kind: "error",
          query: state.query,
          error: { kind: "unexpected", status: 200 },
        }
      }
      return { kind: "abstained", response: event.response, reason }
    }
    case "FAILURE": {
      if (state.kind !== "loading" || event.requestSeq !== state.requestSeq) return state
      if (event.error.kind === "rate_limited") {
        const retryAfterS = event.error.retryAfterS
        return {
          kind: "error",
          error: event.error,
          query: state.query,
          retryAfterS,
          retryAt: (event.now ?? Date.now()) + retryAfterS * 1000,
        }
      }
      return { kind: "error", error: event.error, query: state.query }
    }
    case "SHOW_RECORDED":
      return recordedState(event.response, event.recordedAt)
    case "PRELOAD":
      if (state.kind !== "idle") return state
      return recordedState(event.response, event.recordedAt)
    case "RESET":
      return initialQueryState
  }
}

function recordedState(response: FinRAGResponse, recordedAt: string): QueryState {
  if (response.status === "answered") {
    return { kind: "answered", response, recorded: { recordedAt } }
  }
  const reason = response.abstention_reason
  if (reason === undefined || reason === null) {
    return { kind: "error", query: response.query, error: { kind: "unexpected", status: 200 } }
  }
  return { kind: "abstained", response, reason, recorded: { recordedAt } }
}
