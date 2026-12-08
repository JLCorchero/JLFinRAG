import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import type { FinRAGResponse } from "@/api/types"
import App from "@/App"
import { ABSTENTION_LABELS } from "@/lib/queryState"
import { readFixture } from "@/test/readFixture"

const answered = readFixture<FinRAGResponse>("answered.json")
const abstentions = [
  ["abstained_low_retrieval_score.json", "low_retrieval_score"],
  ["abstained_citation_verification_failed.json", "citation_verification_failed"],
  ["abstained_llm_declined.json", "llm_declined"],
  ["abstained_provider_error.json", "provider_error"],
] as const

function apiResponse(payload: unknown, status = 200): Response {
  return {
    ok: status === 200,
    status,
    json: async () => payload,
  } as Response
}

function fetchFor(payload: unknown, status = 200) {
  return vi.fn<typeof fetch>(async () => apiResponse(payload, status))
}

async function submitQuery(fetchImpl: typeof fetch, query = "¿Qué exige DORA?") {
  render(<App fetchImpl={fetchImpl} />)
  fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
    target: { value: query },
  })
  fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
}

function responseWithSecondCitation(): FinRAGResponse {
  const result = structuredClone(answered)
  const source = result.retrieval_trace.final[0]!
  const second = {
    ...source,
    citation_id: "C2",
    final_rank: 2,
    rerank_score: 0.74,
    chunk: {
      ...source.chunk,
      chunk_id: "32022R2554:art-20:0",
      articulo: "20",
      citation_label: "DORA · Art. 20",
      text: "Las entidades deberán mantener una gestión adecuada de incidentes.",
    },
  }
  result.retrieval_trace.candidates.push(second)
  result.retrieval_trace.final.push(second)
  result.claims![0]!.citation_ids.push("C2")
  result.citations!.push({
    ...result.citations![0]!,
    citation_id: "C2",
    chunk_id: second.chunk.chunk_id,
    label: second.chunk.citation_label,
    text: second.chunk.text,
  })
  return result
}

describe("UI del chat y del Inspector de Evidencia (T5.6)", () => {
  it("CA1: presenta claims, chips y la primera cita literal con su fuente oficial", async () => {
    const fetchImpl = fetchFor(answered)
    await submitQuery(fetchImpl)

    expect(await screen.findByText(answered.claims![0]!.text, { selector: "p" })).toBeTruthy()
    const chip = screen.getByRole("button", { name: "[DORA · Art. 19.4]" })
    expect(chip.getAttribute("aria-pressed")).toBe("true")
    expect(screen.getByText(answered.citations![0]!.text, { selector: "blockquote" })).toBeTruthy()
    const link = screen.getByRole("link", { name: "Ver en fuente oficial" })
    expect(link.getAttribute("href")).toBe(answered.citations![0]!.url_oficial)
    expect(link.getAttribute("target")).toBe("_blank")
    expect(link.getAttribute("rel")).toContain("noopener")
  })

  it("CA2: selecciona otra cita con ratón y con teclado, sin perder el estado accesible", async () => {
    const fetchImpl = fetchFor(responseWithSecondCitation())
    await submitQuery(fetchImpl)
    const first = await screen.findByRole("button", { name: "[DORA · Art. 19.4]" })
    const second = await screen.findByRole("button", { name: "[DORA · Art. 20]" })

    fireEvent.click(first)
    fireEvent.click(second)
    expect(second.getAttribute("aria-pressed")).toBe("true")
    expect(first.getAttribute("aria-pressed")).toBe("false")
    expect(screen.getByText("Las entidades deberán mantener una gestión adecuada de incidentes.", { selector: "blockquote" })).toBeTruthy()

    second.focus()
    expect(document.activeElement).toBe(second)
    fireEvent.keyDown(second, { key: "Enter", code: "Enter" })
    // jsdom no implementa la activación de teclado nativa del botón: se dispara el click
    // que el navegador genera para Enter, conservando el foco en el chip.
    fireEvent.click(second)
    expect(second.getAttribute("aria-pressed")).toBe("true")
    expect(document.activeElement).toBe(second)
  })

  it("Seguridad: no enlaza una url_oficial con esquema no http(s) y muestra el aviso", async () => {
    const unsafe = structuredClone(answered)
    unsafe.citations![0]!.url_oficial = "javascript:alert(1)"
    await submitQuery(fetchFor(unsafe))

    expect(await screen.findByText("Enlace oficial no disponible")).toBeTruthy()
    expect(document.querySelector('a[href="javascript:alert(1)"]')).toBeNull()
    expect(screen.queryByRole("link", { name: "Ver en fuente oficial" })).toBeNull()
  })

  it("Seguridad: trata el texto de una afirmación como texto y no como HTML", async () => {
    const unsafe = structuredClone(answered)
    unsafe.claims![0]!.text = '<img src=x onerror="alert(1)">Texto no ejecutable'
    const fetchImpl = fetchFor(unsafe)
    await submitQuery(fetchImpl)

    expect(await screen.findByText(unsafe.claims![0]!.text, { selector: "p" })).toBeTruthy()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  it.each(abstentions)("CA3: la fixture %s muestra abstención, motivo y traza sin citas", async (fixture, reason) => {
    const response = readFixture<FinRAGResponse>(fixture)
    const fetchImpl = fetchFor(response)
    await submitQuery(fetchImpl)

    expect(await screen.findByRole("heading", { name: "No lo sé" })).toBeTruthy()
    expect(screen.getByText(ABSTENTION_LABELS[reason])).toBeTruthy()
    expect(screen.queryByRole("button", { name: /^\[.+ · Art\./ })).toBeNull()
    expect(screen.getByRole("heading", { name: "Traza de evidencia" })).toBeTruthy()
    if (reason === "low_retrieval_score") {
      expect(screen.getByText("máximo 0.200 < τ 0.500")).toBeTruthy()
    }
  })

  it("CA4: muestra τ, una barra y una fila por chunk final; sin gate no dibuja el umbral", async () => {
    const fetchImpl = fetchFor(answered)
    const { unmount } = render(<App fetchImpl={fetchImpl} />)
    fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
      target: { value: "¿Qué exige DORA?" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    expect(await screen.findByText("τ = 0.500 · máximo 0.910")).toBeTruthy()
    const chart = screen.getByLabelText("Puntuaciones del reranker por fragmento, umbral tau 0.500")
    expect(within(chart).getAllByRole("listitem", { name: /score 0\.910/ })).toHaveLength(
      answered.retrieval_trace.final.length,
    )
    const body = screen.getByRole("table", { name: "Puntuaciones de los fragmentos finales recuperados" }).querySelector("tbody")
    expect(body?.querySelectorAll("tr")).toHaveLength(answered.retrieval_trace.final.length)
    expect(document.querySelectorAll(".tau-marker")).toHaveLength(answered.retrieval_trace.final.length)

    const withoutGate = structuredClone(answered)
    withoutGate.retrieval_trace.mode = "dense"
    withoutGate.retrieval_trace.tau = null
    withoutGate.retrieval_trace.max_rerank_score = null
    withoutGate.retrieval_trace.reranker_model = null
    withoutGate.retrieval_trace.latencies.rerank_ms = null
    withoutGate.retrieval_trace.final.forEach((item) => (item.rerank_score = null))
    withoutGate.retrieval_trace.candidates.forEach((item) => (item.rerank_score = null))
    unmount()
    const noGateFetch = fetchFor(withoutGate)
    render(<App fetchImpl={noGateFetch} />)
    fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
      target: { value: "consulta densa" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    expect(await screen.findByText("Modo sin gate τ")).toBeTruthy()
    expect(document.querySelectorAll(".tau-marker")).toHaveLength(0)
  })

  it("CA5: la pregunta, los filtros y el modo se envían en el body", async () => {
    // T6.9: los chips de ejemplo con grabación ya no llaman a la API (App.demo.test.tsx);
    // aquí se comprueba el envío en vivo desde el textarea.
    const fetchImpl = fetchFor(readFixture<FinRAGResponse>("abstained_low_retrieval_score.json"))
    const queryCalls = () =>
      fetchImpl.mock.calls.filter(([input]) => String(input) === "/api/query")
    render(<App fetchImpl={fetchImpl} />)
    const trapQuery =
      "¿Qué umbral en euros de movimiento de efectivo obliga a remitir comunicación mensual sistemática al SEPBLAC bajo la Ley 10/2010 de prevención del blanqueo de capitales?"
    fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
      target: { value: trapQuery },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    await waitFor(() => expect(queryCalls()).toHaveLength(1))
    expect(JSON.parse(String(queryCalls()[0]?.[1]?.body)).query).toBe(trapQuery)

    fireEvent.click(screen.getByRole("button", { name: "DORA" }))
    fireEvent.change(screen.getByRole("combobox", { name: "Modo de búsqueda" }), {
      target: { value: "dense" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    await waitFor(() => expect(queryCalls()).toHaveLength(2))
    const submitted = JSON.parse(String(queryCalls()[1]?.[1]?.body))
    expect(submitted.filters.normas).toContain("DORA")
    expect(submitted.mode).toBe("dense")
  })

  it("CA6: anuncia la carga y permite reintentar un 503 con la misma consulta", async () => {
    let callCount = 0
    let rejectFirst!: (response: Response) => void
    const firstPending = new Promise<Response>((resolve) => {
      rejectFirst = resolve
    })
    const fetchImpl = vi.fn<typeof fetch>(() => {
      callCount += 1
      return callCount === 1
        ? firstPending
        : Promise.resolve(apiResponse(answered))
    })
    render(<App fetchImpl={fetchImpl} />)
    const textarea = screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" })
    fireEvent.change(textarea, { target: { value: "Consulta para reintentar" } })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    expect(screen.getByRole("status").textContent).toContain("Buscando en el corpus…")
    rejectFirst(apiResponse({ detail: "Servicio de recuperación no disponible temporalmente" }, 503))
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Servicio de recuperación no disponible temporalmente",
    )
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }))
    await screen.findByRole("button", { name: "[DORA · Art. 19.4]" })
    expect(fetchImpl).toHaveBeenCalledTimes(2)
    expect(JSON.parse(String(fetchImpl.mock.calls[1]?.[1]?.body)).query).toBe(
      "Consulta para reintentar",
    )
  })

  it("CA7: etiqueta, contador, maxLength y envío deshabilitado con consulta vacía", () => {
    const fetchImpl = fetchFor(answered)
    render(<App fetchImpl={fetchImpl} />)
    const textarea = screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" })
    expect(screen.getByRole("button", { name: "Consultar" }).hasAttribute("disabled")).toBe(true)
    expect(screen.getByText("0/2000")).toBeTruthy()
    expect(textarea.getAttribute("maxLength")).toBe("2000")
    fireEvent.change(textarea, { target: { value: "x".repeat(2000) } })
    expect(screen.getByText("2000/2000")).toBeTruthy()
    expect((textarea as HTMLTextAreaElement).value).toBe("x".repeat(2000))
  })

  it("CA8: expone landmarks, regiones nombradas, botones y label del textarea", () => {
    render(<App fetchImpl={fetchFor(answered)} />)
    expect(screen.getByRole("banner")).toBeTruthy()
    expect(screen.getByRole("main")).toBeTruthy()
    expect(screen.getByRole("region", { name: "Chat normativo" })).toBeTruthy()
    expect(screen.getByRole("region", { name: "Inspector de Evidencia" })).toBeTruthy()
    expect(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" })).toBeTruthy()
    for (const button of screen.getAllByRole("button")) {
      expect(button.textContent?.trim() || button.getAttribute("aria-label")).toBeTruthy()
    }
  })
})
