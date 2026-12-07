import { describe, expect, it, vi } from "vitest"

import { getEvalSummary, getHealth, queryFinRAG } from "@/api/client"
import type { QueryRequest } from "@/api/types"

function makeFetch(status: number, body: unknown) {
  return vi.fn<typeof fetch>(async () => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }) as Response)
}

const request: QueryRequest = {
  query: "¿Qué exige DORA sobre incidentes?",
  filters: { normas: ["DORA"], articulo: "19" },
  mode: "hybrid_rerank",
}

describe("cliente HTTP de FinRAG", () => {
  it("devuelve los datos de una respuesta 200", async () => {
    const body = { request_id: "req-test", status: "answered" }
    const fetchImpl = makeFetch(200, body)

    const result = await queryFinRAG(request, { fetchImpl })

    expect(result).toEqual({ ok: true, data: body })
  })

  it("conserva detail en respuestas 422", async () => {
    const detail = [{ loc: ["body", "query"], msg: "Campo obligatorio", type: "missing" }]
    const result = await queryFinRAG(request, { fetchImpl: makeFetch(422, { detail }) })

    expect(result).toEqual({ ok: false, error: { kind: "validation", detail } })
  })

  it("expone el mensaje exacto de servicio no disponible en 503", async () => {
    const message = "Servicio de recuperación no disponible temporalmente"
    const result = await queryFinRAG(request, { fetchImpl: makeFetch(503, { detail: message }) })

    expect(result).toEqual({ ok: false, error: { kind: "unavailable", message } })
  })

  it("clasifica rechazos de fetch como error de red y nunca lanza", async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => {
      throw new Error("sin conexión")
    })

    await expect(queryFinRAG(request, { fetchImpl })).resolves.toEqual({
      ok: false,
      error: { kind: "network" },
    })
  })

  it("clasifica un aborto como error aborted", async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => {
      throw new DOMException("Petición cancelada", "AbortError")
    })

    const result = await queryFinRAG(request, { fetchImpl })

    expect(result).toEqual({ ok: false, error: { kind: "aborted" } })
  })

  it("clasifica otros estados con su código HTTP", async () => {
    const result = await queryFinRAG(request, { fetchImpl: makeFetch(500, { detail: "fallo" }) })

    expect(result).toEqual({ ok: false, error: { kind: "unexpected", status: 500 } })
  })

  it("envía el QueryRequest exacto a la ruta relativa con JSON", async () => {
    const fetchImpl = makeFetch(200, {})

    await queryFinRAG(request, { fetchImpl })

    expect(fetchImpl).toHaveBeenCalledOnce()
    const [url, init] = fetchImpl.mock.calls[0]!
    expect(url).toBe("/api/query")
    expect(init?.method).toBe("POST")
    expect(init?.headers).toEqual({ "content-type": "application/json" })
    expect(init?.body).toBe(JSON.stringify(request))
  })

  it("usa las rutas GET de salud y resumen de evaluación", async () => {
    const healthFetch = makeFetch(200, {})
    const summaryFetch = makeFetch(200, [])

    await getHealth({ fetchImpl: healthFetch })
    await getEvalSummary({ fetchImpl: summaryFetch })

    expect(healthFetch.mock.calls[0]?.[0]).toBe("/api/health")
    expect(healthFetch.mock.calls[0]?.[1]?.method).toBe("GET")
    expect(summaryFetch.mock.calls[0]?.[0]).toBe("/api/eval/summary")
    expect(summaryFetch.mock.calls[0]?.[1]?.method).toBe("GET")
  })
})
