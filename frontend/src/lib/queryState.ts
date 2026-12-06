import type { ApiError } from "@/api/client"
import type { AbstentionReason, FinRAGResponse } from "@/api/types"

export type LoadingStage = "retrieval" | "rerank" | "llm" | "verifier"

export const LOADING_STAGES: ReadonlyArray<{
  stage: LoadingStage
  fromMs: number
  toMs: number | null
}> = [
  { stage: "retrieval", fromMs: 0, toMs: 4000 },
  { stage: "rerank", fromMs: 4000, toMs: 14000 },
  { stage: "llm", fromMs: 14000, toMs: 30000 },
  { stage: "verifier", fromMs: 30000, toMs: null },
]

export const STAGE_LABELS: Record<LoadingStage, string> = {
  retrieval: "Buscando en el corpus…",
  rerank: "Reordenando evidencia…",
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
  | { kind: "answered"; response: FinRAGResponse }
  | { kind: "abstained"; response: FinRAGResponse; reason: AbstentionReason }
  | { kind: "error"; error: ApiError; query: string }

export type QueryEvent =
  | { type: "SUBMIT"; query: string; now: number }
  | { type: "TICK"; now: number }
  | { type: "SUCCESS"; requestSeq: number; response: FinRAGResponse }
  | { type: "FAILURE"; requestSeq: number; error: ApiError }
  | { type: "RESET" }

export const initialQueryState: QueryState = { kind: "idle" }

export function stageForElapsed(_elapsedMs: number): LoadingStage {
  return "retrieval"
}

export function queryStateReducer(state: QueryState, event: QueryEvent): QueryState {
  void event
  return state
}
