import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import type { AblationRow, FinRAGResponse } from "@/api/types"
import App from "@/App"
import { readFixture } from "@/test/readFixture"

const evalRows = readFixture<AblationRow[]>("eval_summary.json")
const answered = readFixture<FinRAGResponse>("answered.json")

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

// Enruta por URL: /api/eval/summary devuelve las métricas y cualquier otra ruta la consulta.
function routedFetch(metrics: unknown, query: unknown = answered) {
  return vi.fn<typeof fetch>(async (input) =>
    String(input) === "/api/eval/summary" ? apiResponse(metrics) : apiResponse(query),
  )
}

function openMetrics() {
  fireEvent.click(screen.getByRole("tab", { name: "Métricas & Ablation" }))
}

async function renderMetrics(rows: unknown = evalRows) {
  const fetchImpl = fetchFor(rows)
  render(<App fetchImpl={fetchImpl} />)
  openMetrics()
  await screen.findByRole("table", { name: "Nivel A" })
  return fetchImpl
}

function bodyRows(tableName: string): HTMLTableRowElement[] {
  const table = screen.getByRole("table", { name: tableName })
  return Array.from(table.querySelectorAll("tbody tr"))
}

function cellsOf(row: HTMLTableRowElement): string[] {
  return Array.from(row.querySelectorAll("th, td")).map((cell) => cell.textContent ?? "")
}

describe("Pestaña Métricas & Ablation (T5.7)", () => {
  it("CA1: pide /api/eval/summary una vez y no repite la petición al volver", async () => {
    const fetchImpl = await renderMetrics()
    expect(fetchImpl).toHaveBeenCalledTimes(1)
    expect(fetchImpl.mock.calls[0]?.[0]).toBe("/api/eval/summary")

    fireEvent.click(screen.getByRole("tab", { name: "Consulta" }))
    openMetrics()
    await screen.findByRole("table", { name: "Nivel A" })
    expect(fetchImpl).toHaveBeenCalledTimes(1)
  })

  it("CA2: una tabla con caption por nivel y una fila por AblationRow, en orden", async () => {
    await renderMetrics()
    expect(screen.getByRole("table", { name: "Nivel A" })).toBeTruthy()
    expect(screen.getByRole("table", { name: "Nivel B" })).toBeTruthy()

    for (const nivel of ["A", "B"] as const) {
      const expected = evalRows.filter((row) => row.nivel === nivel)
      const rows = bodyRows(`Nivel ${nivel}`)
      expect(rows).toHaveLength(expected.length)
      rows.forEach((row, index) => {
        expect(cellsOf(row)[0]?.startsWith(expected[index]!.fila)).toBe(true)
      })
    }
  })

  it("CA3: muestra los valores de la fixture formateados y no hardcodeados", async () => {
    await renderMetrics()
    const final = evalRows.find((row) => row.status === "final")!
    const report = final.report!
    const cells = cellsOf(bodyRows("Nivel A")[0]!)

    expect(cells[1]).toContain(report.mode)
    expect(cells[1]).toContain(report.reranker_model!)
    expect(cells[1]).toContain(report.llm_model!)
    expect(cells.slice(2)).toEqual([
      report.retrieval.recall_at_5.toFixed(3),
      report.retrieval.mrr.toFixed(3),
      report.retrieval.ndcg_at_5.toFixed(3),
      report.generation!.faithfulness!.toFixed(3),
      report.generation!.answer_relevancy!.toFixed(3),
      report.generation!.citation_precision.toFixed(3),
      report.generation!.citation_recall.toFixed(3),
      report.abstention!.f1.toFixed(3),
      (report.latency.p50_ms / 1000).toFixed(1),
      (report.latency.p95_ms / 1000).toFixed(1),
    ])
  })

  it("CA3b: al cambiar recall_at_5 en la respuesta cambia el valor mostrado", async () => {
    const changed = structuredClone(evalRows)
    changed[0]!.report!.retrieval.recall_at_5 = 0.5
    await renderMetrics(changed)
    expect(cellsOf(bodyRows("Nivel A")[0]!)[2]).toBe("0.500")
  })

  it("CA4: una fila incompleta muestra 'pendiente' sin números y su nota al pie", async () => {
    await renderMetrics()
    const row = bodyRows("Nivel B")[0]!
    const pending = within(row).getByText("pendiente")
    expect(pending.getAttribute("colspan")).toBe("10")
    expect(cellsOf(row).slice(1).some((text) => /\d/.test(text))).toBe(false)

    const note = screen.getByText("Informe pendiente de completar.")
    expect(note.closest("li")?.id).toBe("nota-B-1")
    expect(row.querySelector("a")?.getAttribute("href")).toBe("#nota-B-1")
  })

  it("CA5: una métrica null se muestra como —", async () => {
    const copy = structuredClone(evalRows)
    copy[0]!.report!.generation = null
    copy[0]!.report!.abstention = null
    await renderMetrics(copy)
    const cells = cellsOf(bodyRows("Nivel A")[0]!)
    expect(cells.slice(5, 10)).toEqual(["—", "—", "—", "—", "—"])
    expect(cells[2]).toBe("0.900")
  })

  it("CA6: un 503 muestra el error y Reintentar vuelve a pedir los datos", async () => {
    let calls = 0
    const fetchImpl = vi.fn<typeof fetch>(async () => {
      calls += 1
      return calls === 1
        ? apiResponse({ detail: "Servicio de métricas no disponible temporalmente" }, 503)
        : apiResponse(evalRows)
    })
    render(<App fetchImpl={fetchImpl} />)
    openMetrics()

    const alert = await screen.findByRole("alert")
    expect(alert.textContent).toContain("Servicio de métricas no disponible temporalmente")
    fireEvent.click(within(alert).getByRole("button", { name: "Reintentar" }))

    await screen.findByRole("table", { name: "Nivel A" })
    expect(fetchImpl).toHaveBeenCalledTimes(2)
  })

  it("CA7: tablist con dos tabs, aria-selected correcto y navegación con flechas", async () => {
    render(<App fetchImpl={routedFetch(evalRows)} />)
    expect(screen.getByRole("tablist")).toBeTruthy()
    const tabs = screen.getAllByRole("tab")
    expect(tabs).toHaveLength(2)
    expect(screen.getByRole("tab", { name: "Consulta" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.getByRole("tab", { name: "Métricas & Ablation" }).getAttribute("aria-selected")).toBe(
      "false",
    )

    fireEvent.keyDown(screen.getByRole("tab", { name: "Consulta" }), { key: "ArrowRight" })
    expect(screen.getByRole("tab", { name: "Métricas & Ablation" }).getAttribute("aria-selected")).toBe(
      "true",
    )
    expect(screen.getByRole("tabpanel").id).toBe("panel-metricas")
    await screen.findByRole("table", { name: "Nivel A" })
  })

  it("CA7b: el estado de una consulta contestada sigue visible al volver a Consulta", async () => {
    render(<App fetchImpl={routedFetch(evalRows)} />)
    fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
      target: { value: "¿Qué plazo fija DORA?" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    await screen.findByRole("button", { name: "[DORA · Art. 19.4]" })

    openMetrics()
    await screen.findByRole("table", { name: "Nivel A" })
    fireEvent.keyDown(screen.getByRole("tab", { name: "Métricas & Ablation" }), { key: "ArrowLeft" })

    expect(screen.getByRole("tab", { name: "Consulta" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.getByRole("tabpanel").id).toBe("panel-consulta")
    expect(screen.getByRole("button", { name: "[DORA · Art. 19.4]" })).toBeTruthy()
    expect(
      screen.getByText(answered.claims![0]!.text, { selector: "p" }),
    ).toBeTruthy()
    await waitFor(() => expect(screen.getByRole("heading", { name: "Chat normativo" })).toBeTruthy())
  })

  it("P1-2: el landmark main y el skip-link siguen válidos al mostrar Métricas", async () => {
    render(<App fetchImpl={routedFetch(evalRows)} />)
    openMetrics()
    await screen.findByRole("table", { name: "Nivel A" })

    expect(screen.getByRole("main")).toBeTruthy()
    const skip = screen.getByRole("link", { name: "Saltar al contenido" })
    expect(skip.getAttribute("href")).toBe("#contenido-principal")
    expect(document.getElementById("contenido-principal")?.tagName).toBe("MAIN")
    expect(document.querySelector(skip.getAttribute("href")!)).toBe(screen.getByRole("main"))
  })
})
