import { describe, expect, it } from "vitest"

import { readFixture } from "@/test/readFixture"
import type { AbstentionReason, FinRAGResponse } from "@/api/types"
import {
  ABSTENTION_LABELS,
  initialQueryState,
  LOADING_STAGES,
  queryStateReducer,
  stageForElapsed,
  STAGE_LABELS,
  type QueryState,
} from "@/lib/queryState"

const answered = readFixture<FinRAGResponse>("answered.json")

const abstentions: Array<{ fixture: string; reason: AbstentionReason }> = [
  { fixture: "abstained_low_retrieval_score.json", reason: "low_retrieval_score" },
  { fixture: "abstained_llm_declined.json", reason: "llm_declined" },
  { fixture: "abstained_provider_error.json", reason: "provider_error" },
  {
    fixture: "abstained_citation_verification_failed.json",
    reason: "citation_verification_failed",
  },
]

const expectedReasons: AbstentionReason[] = [
  "low_retrieval_score",
  "citation_verification_failed",
  "llm_declined",
  "provider_error",
]

describe("reducer de estado de consulta", () => {
  it("transita de idle a loading en retrieval al enviar una consulta", () => {
    const state = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "¿Qué exige DORA?",
      now: 1000,
    })

    expect(state).toEqual({
      kind: "loading",
      requestSeq: 1,
      query: "¿Qué exige DORA?",
      startedAt: 1000,
      stage: "retrieval",
    })
  })

  it("acepta una respuesta contestada", () => {
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: answered.query,
      now: 0,
    })

    expect(queryStateReducer(loading, { type: "SUCCESS", requestSeq: 1, response: answered })).toEqual({
      kind: "answered",
      response: answered,
    })
  })

  it.each(abstentions)("acepta la abstención $reason con motivo verificado", ({ fixture, reason }) => {
    const response = readFixture<FinRAGResponse>(fixture)
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: response.query,
      now: 0,
    })

    expect(queryStateReducer(loading, { type: "SUCCESS", requestSeq: 1, response })).toEqual({
      kind: "abstained",
      response,
      reason,
    })
  })

  it("convierte una abstención sin motivo en unexpected, sin inventar uno", () => {
    const missingReason = { ...readFixture<FinRAGResponse>("abstained_llm_declined.json") }
    missingReason.abstention_reason = null
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: missingReason.query,
      now: 0,
    })

    expect(
      queryStateReducer(loading, { type: "SUCCESS", requestSeq: 1, response: missingReason }),
    ).toEqual({ kind: "error", query: missingReason.query, error: { kind: "unexpected", status: 200 } })
  })

  it("conserva la consulta al fallar y permite resetear a idle", () => {
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "consulta original",
      now: 0,
    })
    const failed = queryStateReducer(loading, {
      type: "FAILURE",
      requestSeq: 1,
      error: { kind: "network" },
    })

    expect(failed).toEqual({ kind: "error", query: "consulta original", error: { kind: "network" } })
    expect(queryStateReducer(failed, { type: "RESET" })).toEqual({ kind: "idle" })
  })

  it("guarda el tiempo de reintento absoluto para un rate limit", () => {
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "consulta limitada",
      now: 1000,
    })
    const failed = queryStateReducer(loading, {
      type: "FAILURE",
      requestSeq: 1,
      error: { kind: "rate_limited", retryAfterS: 7 },
      now: 1234,
    })

    expect(failed).toEqual({
      kind: "error",
      error: { kind: "rate_limited", retryAfterS: 7 },
      query: "consulta limitada",
      retryAfterS: 7,
      retryAt: 8234,
    })
  })

  it("ignora un rate limit de una respuesta obsoleta", () => {
    const first = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "consulta A",
      now: 1000,
    })
    const current = queryStateReducer(first, {
      type: "SUBMIT",
      query: "consulta B",
      now: 2000,
    })
    const stale = queryStateReducer(current, {
      type: "FAILURE",
      requestSeq: 1,
      error: { kind: "rate_limited", retryAfterS: 60 },
      now: 3000,
    })

    expect(stale).toBe(current)
  })

  it.each(["", "   ", "\n\t"])("ignora una consulta vacía (%j)", (query) => {
    expect(queryStateReducer(initialQueryState, { type: "SUBMIT", query, now: 10 })).toBe(
      initialQueryState,
    )
  })

  it("ignora resultados obsoletos y éxitos recibidos fuera de loading", () => {
    const requestA = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "A",
      now: 10,
    })
    const requestB = queryStateReducer(requestA, { type: "SUBMIT", query: "B", now: 20 })

    expect(requestB.kind).toBe("loading")
    if (requestB.kind !== "loading") return
    expect(requestB.requestSeq).toBe(2)
    expect(
      queryStateReducer(requestB, { type: "SUCCESS", requestSeq: 1, response: answered }),
    ).toBe(requestB)
    expect(
      queryStateReducer(initialQueryState, { type: "SUCCESS", requestSeq: 1, response: answered }),
    ).toBe(initialQueryState)
  })

  it("SHOW_RECORDED reemplaza idle o loading e ignora después un SUCCESS tardío", () => {
    const recordedAt = "2026-12-07T11:39:14.305567Z"
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: answered.query,
      now: 10,
    })
    const shown = queryStateReducer(loading, {
      type: "SHOW_RECORDED",
      response: answered,
      recordedAt,
    })

    expect(shown).toEqual({ kind: "answered", response: answered, recorded: { recordedAt } })
    expect(queryStateReducer(shown, { type: "SUCCESS", requestSeq: 1, response: answered })).toBe(
      shown,
    )
  })

  it("SHOW_RECORDED conserva la abstención grabada y PRELOAD solo reemplaza idle", () => {
    const recordedAt = "2026-12-07T11:39:14.305567Z"
    const abstained = readFixture<FinRAGResponse>("abstained_llm_declined.json")
    const shown = queryStateReducer(initialQueryState, {
      type: "SHOW_RECORDED",
      response: abstained,
      recordedAt,
    })
    const preloaded = queryStateReducer(initialQueryState, {
      type: "PRELOAD",
      response: answered,
      recordedAt,
    })

    expect(shown).toEqual({
      kind: "abstained",
      response: abstained,
      reason: "llm_declined",
      recorded: { recordedAt },
    })
    expect(preloaded).toEqual({ kind: "answered", response: answered, recorded: { recordedAt } })

    const error: QueryState = { kind: "error", error: { kind: "network" }, query: "fallida" }
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "en curso",
      now: 0,
    })
    for (const state of [loading, shown, error]) {
      expect(
        queryStateReducer(state, { type: "PRELOAD", response: answered, recordedAt }),
      ).toBe(state)
    }
  })

  it("SUBMIT desde una respuesta grabada elimina sus metadatos", () => {
    const recorded: QueryState = {
      kind: "answered",
      response: answered,
      recorded: { recordedAt: "2026-12-07T11:39:14.305567Z" },
    }

    expect(queryStateReducer(recorded, { type: "SUBMIT", query: "consulta en vivo", now: 50 })).toEqual({
      kind: "loading",
      requestSeq: 1,
      query: "consulta en vivo",
      startedAt: 50,
      stage: "retrieval",
    })
  })

  it.each([
    [-1, "retrieval"],
    [0, "retrieval"],
    [2999, "retrieval"],
    [3000, "rerank"],
    [19999, "rerank"],
    [20000, "llm"],
    [22999, "llm"],
    [23000, "verifier"],
    [120000, "verifier"],
  ] as const)("calcula la etapa en %i ms", (elapsed, stage) => {
    expect(stageForElapsed(elapsed)).toBe(stage)
  })

  it("avanza las etapas al hacer TICK y no retrocede si el reloj retrocede", () => {
    const loading = queryStateReducer(initialQueryState, {
      type: "SUBMIT",
      query: "consulta",
      now: 1000,
    })
    const advanced = queryStateReducer(loading, { type: "TICK", now: 6000 })

    expect(advanced).toMatchObject({ kind: "loading", stage: "rerank" })
    expect(queryStateReducer(advanced, { type: "TICK", now: 1200 })).toBe(advanced)
    expect(queryStateReducer(initialQueryState, { type: "TICK", now: 6000 })).toBe(initialQueryState)
    expect(LOADING_STAGES).toEqual([
      { stage: "retrieval", fromMs: 0, toMs: 3000 },
      { stage: "rerank", fromMs: 3000, toMs: 20000 },
      { stage: "llm", fromMs: 20000, toMs: 23000 },
      { stage: "verifier", fromMs: 23000, toMs: null },
    ])
    expect(STAGE_LABELS.rerank).toBe("Reranker local en CPU (~18 s)…")
  })

  it("expone un texto para cada valor definido de AbstentionReason", () => {
    expect(Object.keys(ABSTENTION_LABELS).sort()).toEqual([...expectedReasons].sort())
    expect(Object.values(ABSTENTION_LABELS).every((label) => label.trim().length > 0)).toBe(true)
  })
})
