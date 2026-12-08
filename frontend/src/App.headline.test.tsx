import { render, screen, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import type { AblationRow } from "@/api/types"
import App from "@/App"
import { NORMA_OPTIONS } from "@/lib/normas"
import { readDemo } from "@/test/readDemo"

const demoRows = readDemo<AblationRow[]>("eval_summary.json")
const servedA = demoRows.find((row) => row.nivel === "A" && row.nota === "Configuración servida")!
const servedB = demoRows.find((row) => row.nivel === "B" && row.nota === "Configuración servida")!
const formatRatio = (value: number) =>
  new Intl.NumberFormat("es-ES", { minimumFractionDigits: 3, maximumFractionDigits: 3 }).format(value)

function apiResponse(payload: unknown): Response {
  return { ok: true, status: 200, json: async () => payload } as Response
}

describe("franja ejecutiva con métricas servidas", () => {
  it("muestra el número de normas y las dos métricas que vienen de la API", async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => apiResponse(demoRows))
    render(<App fetchImpl={fetchImpl} />)

    const headline = await screen.findByRole("region", { name: "Cifras clave" })
    await waitFor(() => expect(headline.textContent).toContain("Recall@5 "))
    expect(headline.textContent).toContain("cada cita verificada contra el texto recuperado")
    expect(headline.textContent).toContain(`${NORMA_OPTIONS.length} normas oficiales`)
    expect(headline.textContent).toContain(`Recall@5 ${formatRatio(servedA.report!.retrieval.recall_at_5)}`)
    expect(headline.textContent).toContain(`Abstention F1 ${formatRatio(servedB.report!.abstention!.f1)}`)
    await waitFor(() => expect(fetchImpl).toHaveBeenCalledWith("/api/eval/summary", expect.anything()))
  })

  it("omite las cifras tras un fallo de red sin sustituirlas por constantes", async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => {
      throw new TypeError("red no disponible")
    })
    render(<App fetchImpl={fetchImpl} />)

    const headline = await screen.findByRole("region", { name: "Cifras clave" })
    await waitFor(() => expect(fetchImpl).toHaveBeenCalled())
    expect(headline.textContent).toContain("cada cita verificada contra el texto recuperado")
    expect(headline.textContent).toContain(`${NORMA_OPTIONS.length} normas oficiales`)
    expect(headline.textContent).not.toMatch(/Recall@5\s+\d/)
    expect(headline.textContent).not.toMatch(/Abstention F1\s+\d/)
    await waitFor(() => expect(fetchImpl).toHaveBeenCalledTimes(1))
  })
})
