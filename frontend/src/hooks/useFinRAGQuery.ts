import { useEffect, useReducer, useRef } from "react"

import { queryFinRAG } from "@/api/client"
import { initialQueryState, queryStateReducer } from "@/lib/queryState"
import type { QueryRequest } from "@/api/types"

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

  const submit = (
    query: string,
    filters?: QueryRequest["filters"],
    mode?: QueryRequest["mode"],
  ): void => {
    if (!query.trim()) return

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
    dispatch({ type: "SUBMIT", query, now: now() })

    void queryFinRAG(request, { signal: controller.signal, fetchImpl: opts.fetchImpl }).then(
      (result) => {
        if (activeController.current !== controller) return
        seqRef.current = { loading: false, seq: requestSeq }
        if (result.ok) {
          dispatch({ type: "SUCCESS", requestSeq, response: result.data })
        } else {
          dispatch({ type: "FAILURE", requestSeq, error: result.error })
        }
        activeController.current = null
      },
    )
  }

  const reset = (): void => {
    activeController.current?.abort()
    activeController.current = null
    seqRef.current = { loading: false, seq: 0 }
    dispatch({ type: "RESET" })
  }

  return { state, submit, reset }
}
