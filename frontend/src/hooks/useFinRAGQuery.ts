import { useReducer } from "react"

import { initialQueryState, queryStateReducer } from "@/lib/queryState"
import type { QueryRequest } from "@/api/types"

export type UseFinRAGQueryOptions = {
  fetchImpl?: typeof fetch
  tickMs?: number
  now?: () => number
}

export function useFinRAGQuery(_opts?: UseFinRAGQueryOptions) {
  const [state, dispatch] = useReducer(queryStateReducer, initialQueryState)
  const submit = (
    _query: string,
    _filters?: QueryRequest["filters"],
    _mode?: QueryRequest["mode"],
  ): void => {
    const request: QueryRequest | undefined = undefined
    void request
  }
  const reset = (): void => dispatch({ type: "RESET" })

  return { state, submit, reset }
}
