import { act, renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { FinRAGResponse } from "@/api/types"
import { useFinRAGQuery } from "@/hooks/useFinRAGQuery"
import { readFixture } from "@/test/readFixture"

const answered = readFixture<FinRAGResponse>("answered.json")

type Deferred<T> = {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason: unknown) => void
}

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

function response(data: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => data,
  } as Response
}

afterEach(() => {
  vi.useRealTimers()
})

describe("hook de consulta FinRAG", () => {
  it("pasa a loading, estima rerank tras 5 s y luego muestra answered", async () => {
    vi.useFakeTimers()
    const pending = deferred<Response>()
    const fetchImpl = vi.fn<typeof fetch>(() => pending.promise)
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl, tickMs: 500 }))

    act(() => result.current.submit("¿Qué exige DORA?"))
    expect(result.current.state).toMatchObject({ kind: "loading", stage: "retrieval" })
    act(() => vi.advanceTimersByTime(5000))
    expect(result.current.state).toMatchObject({ kind: "loading", stage: "rerank" })

    await act(async () => {
      pending.resolve(response(answered))
      await pending.promise
    })
    expect(result.current.state).toMatchObject({ kind: "answered", response: answered })
  })

  it("aborta la petición previa y descarta su respuesta obsoleta", async () => {
    vi.useFakeTimers()
    const requests = [deferred<Response>(), deferred<Response>()]
    const signals: Array<AbortSignal | null | undefined> = []
    let callIndex = 0
    const fetchImpl = vi.fn<typeof fetch>((_input, init) => {
      signals.push(init?.signal)
      const pending = requests[callIndex++]
      if (!pending) throw new Error("llamada inesperada")
      return pending.promise
    })
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl }))

    act(() => result.current.submit("consulta A"))
    act(() => result.current.submit("consulta B"))

    expect(signals[0]?.aborted).toBe(true)
    expect(result.current.state).toMatchObject({ kind: "loading", query: "consulta B" })

    await act(async () => {
      requests[0]!.resolve(response(answered))
      await requests[0]!.promise
    })
    expect(result.current.state).toMatchObject({ kind: "loading", query: "consulta B" })

    await act(async () => {
      requests[1]!.resolve(response(answered))
      await requests[1]!.promise
    })
    expect(result.current.state).toMatchObject({ kind: "answered", response: answered })
  })

  it("al desmontar aborta la petición activa y limpia el intervalo", () => {
    vi.useFakeTimers()
    const pending = deferred<Response>()
    const fetchImpl = vi.fn<typeof fetch>(() => pending.promise)
    const { result, unmount } = renderHook(() => useFinRAGQuery({ fetchImpl, tickMs: 500 }))

    act(() => result.current.submit("consulta en curso"))
    expect(vi.getTimerCount()).toBeGreaterThan(0)
    const signal = fetchImpl.mock.calls[0]?.[1]?.signal

    unmount()

    expect(signal?.aborted).toBe(true)
    expect(vi.getTimerCount()).toBe(0)
  })

  it("dos submit en el mismo tick no dejan la consulta atascada en loading", async () => {
    const requests = [deferred<Response>(), deferred<Response>()]
    let callIndex = 0
    const fetchImpl = vi.fn<typeof fetch>(() => requests[callIndex++]!.promise)
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl }))

    act(() => {
      result.current.submit("consulta A")
      result.current.submit("consulta B")
    })
    await act(async () => {
      requests[1]!.resolve(response(answered))
      await requests[1]!.promise
    })
    expect(result.current.state).toMatchObject({ kind: "answered", response: answered })
  })
})
