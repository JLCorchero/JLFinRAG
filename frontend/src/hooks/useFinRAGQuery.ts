import { useCallback, useEffect, useReducer, useRef } from "react"

import { queryFinRAG } from "@/api/client"
import { initialQueryState, queryStateReducer } from "@/lib/queryState"
import type { FinRAGResponse, QueryRequest } from "@/api/types"

export type UseFinRAGQueryOptions = {
  fetchImpl?: typeof fetch
  tickMs?: number
  now?: () => number
}

export function useFinRAGQuery(opts: UseFinRAGQueryOptions = {}) {
  const [state, dispatch] = useReducer(queryStateReducer, initialQueryState)
  const activeController = useRef<AbortController | null>(null)
  // Espejo síncrono del requestSeq del reducer: dos submit en el mismo tick (antes de
  // re-renderizar) deben obtener secuencias distintas, igual que en el reducer.
  const seqRef = useRef<{ loading: boolean; seq: number }>({ loading: false, seq: 0 })
  // El espejo síncrono cierra la carrera entre recibir 429 y el siguiente render.
  const retryAtRef = useRef<number | null>(null)
  const now = opts.now ?? Date.now
  const tickMs = opts.tickMs ?? 500
  const loadingSeq = state.kind === "loading" ? state.requestSeq : null

  useEffect(() => {
    if (loadingSeq === null) return
    const intervalId = window.setInterval(() => {
      dispatch({ type: "TICK", now: now() })
    }, tickMs)
    return () => window.clearInterval(intervalId)
  }, [loadingSeq, now, tickMs])

  useEffect(
    () => () => {
      activeController.current?.abort()
      activeController.current = null
    },
    [],
  )

  const submit = useCallback((
    query: string,
    filters?: QueryRequest["filters"],
    mode?: QueryRequest["mode"],
  ): void => {
    if (!query.trim()) return
    const submittedAt = now()
    if (retryAtRef.current !== null) {
      if (submittedAt < retryAtRef.current) return
      retryAtRef.current = null
    }

    activeController.current?.abort()
    const controller = new AbortController()
    activeController.current = controller
    const requestSeq = seqRef.current.loading ? seqRef.current.seq + 1 : 1
    seqRef.current = { loading: true, seq: requestSeq }
    const request: QueryRequest = {
      query,
      filters: filters ?? {},
      mode: mode ?? "hybrid_rerank",
    }
    dispatch({ type: "SUBMIT", query, now: submittedAt })

    void queryFinRAG(request, { signal: controller.signal, fetchImpl: opts.fetchImpl }).then(
      (result) => {
        if (activeController.current !== controller) return
        seqRef.current = { loading: false, seq: requestSeq }
        if (result.ok) {
          dispatch({ type: "SUCCESS", requestSeq, response: result.data })
        } else {
          const failedAt = now()
          if (result.error.kind === "rate_limited") {
            retryAtRef.current = failedAt + result.error.retryAfterS * 1000
          }
          dispatch({ type: "FAILURE", requestSeq, error: result.error, now: failedAt })
        }
        activeController.current = null
      },
    )
  }, [now, opts.fetchImpl])

  const reset = useCallback((): void => {
    activeController.current?.abort()
    activeController.current = null
    seqRef.current = { loading: false, seq: 0 }
    retryAtRef.current = null
    dispatch({ type: "RESET" })
  }, [])

  const showRecorded = useCallback((response: FinRAGResponse, recordedAt: string): void => {
    activeController.current?.abort()
    activeController.current = null
    seqRef.current = { loading: false, seq: seqRef.current.seq }
    dispatch({ type: "SHOW_RECORDED", response, recordedAt })
  }, [])

  const preload = useCallback((response: FinRAGResponse, recordedAt: string): void => {
    dispatch({ type: "PRELOAD", response, recordedAt })
  }, [])

  return { state, submit, reset, showRecorded, preload, retryAt: retryAtRef.current }
}
