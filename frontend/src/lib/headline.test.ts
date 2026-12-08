import { describe, expect, it } from "vitest"

import type { AblationRow } from "@/api/types"
import { selectHeadlineMetrics } from "@/lib/headline"
import { readDemo } from "@/test/readDemo"

const demoRows = readDemo<AblationRow[]>("eval_summary.json")

function servedRow(nivel: "A" | "B"): AblationRow {
  return demoRows.find((row) => row.nivel === nivel && row.nota === "Configuración servida")!
}

describe("selectHeadlineMetrics", () => {
  it("selecciona las métricas de las filas finales servidas del nivel A y B", () => {
    const levelA = servedRow("A")
    const levelB = servedRow("B")

    expect(selectHeadlineMetrics(demoRows)).toEqual({
      recallAt5: levelA.report!.retrieval.recall_at_5,
      abstentionF1: levelB.report!.abstention!.f1,
    })
  })

  it("omite solo la cifra de la fila servida incompleta y conserva la otra", () => {
    const rows = structuredClone(demoRows)
    const incompleteA = rows.find((row) => row.fila === servedRow("A").fila)!
    incompleteA.status = "incompleta"
    incompleteA.report = null

    expect(selectHeadlineMetrics(rows)).toEqual({
      recallAt5: null,
      abstentionF1: servedRow("B").report!.abstention!.f1,
    })
  })

  it("omite la cifra correspondiente cuando falta su fila servida", () => {
    const withoutLevelA = demoRows.filter((row) => row.fila !== servedRow("A").fila)
    expect(selectHeadlineMetrics(withoutLevelA)).toEqual({
      recallAt5: null,
      abstentionF1: servedRow("B").report!.abstention!.f1,
    })

    const withoutLevelB = demoRows.filter((row) => row.fila !== servedRow("B").fila)
    expect(selectHeadlineMetrics(withoutLevelB)).toEqual({
      recallAt5: servedRow("A").report!.retrieval.recall_at_5,
      abstentionF1: null,
    })
  })
})
