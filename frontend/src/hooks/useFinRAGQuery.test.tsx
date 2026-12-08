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
  it("preload publica la grabación si el estado sigue idle e ignora una carga tardía durante loading", () => {
    const recordedAt = "2026-12-07T11:39:14.305567Z"
    const fetchImpl = vi.fn<typeof fetch>(() => new Promise<Response>(() => {}))
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl }))

    act(() => result.current.preload(answered, recordedAt))
    expect(result.current.state).toMatchObject({
      kind: "answered",
      response: answered,
      recorded: { recordedAt },
    })

    act(() => result.current.submit("consulta en vivo"))
    const loading = result.current.state
    act(() => result.current.preload(answered, recordedAt))
    expect(result.current.state).toBe(loading)
  })

  it("showRecorded en el mismo tick aborta el envío y descarta su respuesta tardía", async () => {
    const pending = deferred<Response>()
    const fetchImpl = vi.fn<typeof fetch>(() => pending.promise)
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl }))
    const recordedAt = "2026-12-07T11:39:14.305567Z"

    act(() => {
      result.current.submit(answered.query)
      result.current.showRecorded(answered, recordedAt)
    })

    expect(fetchImpl.mock.calls[0]?.[1]?.signal?.aborted).toBe(true)
    expect(result.current.state).toMatchObject({
      kind: "answered",
      response: answered,
      recorded: { recordedAt },
    })

    await act(async () => {
      pending.resolve(response(answered))
      await pending.promise
    })
    expect(result.current.state).toMatchObject({
      kind: "answered",
      response: answered,
      recorded: { recordedAt },
    })
  })

  it("pasa a loading, estima rerank desde 3 s y luego muestra answered", async () => {
    vi.useFakeTimers()
    const pending = deferred<Response>()
    const fetchImpl = vi.fn<typeof fetch>(() => pending.promise)
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl, tickMs: 500 }))

    act(() => result.current.submit("¿Qué exige DORA?"))
    expect(result.current.state).toMatchObject({ kind: "loading", stage: "retrieval" })
    act(() => vi.advanceTimersByTime(3000))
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

  it("bloquea nuevos envíos durante Retry-After, incluso en el mismo tick", async () => {
    vi.useFakeTimers()
    let now = 10_000
    let resolveRateLimit!: (response: Response) => void
    const fetchImpl = vi.fn<typeof fetch>(
      () => new Promise<Response>((resolve) => (resolveRateLimit = resolve)),
    )
    const { result } = renderHook(() => useFinRAGQuery({ fetchImpl, now: () => now }))

    act(() => result.current.submit("primera consulta"))
    await act(async () => {
      resolveRateLimit!({
        ok: false,
        status: 429,
        headers: new Headers({ "Retry-After": "7" }),
        json: async () => ({ detail: "Límite alcanzado", retry_after_s: 7 }),
      } as Response)
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current.state).toMatchObject({
      kind: "error",
      error: { kind: "rate_limited", retryAfterS: 7 },
    })

    act(() => {
      result.current.submit("segundo envío")
      result.current.submit("tercer envío")
    })
    expect(fetchImpl).toHaveBeenCalledTimes(1)

    act(() => {
      now += 7001
      vi.advanceTimersByTime(7001)
    })
    act(() => result.current.submit("consulta tras la espera"))
    expect(fetchImpl).toHaveBeenCalledTimes(2)
  })
})
