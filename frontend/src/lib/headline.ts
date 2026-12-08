import type { AblationRow } from "@/api/types"

export type HeadlineMetrics = {
  recallAt5: number | null
  abstentionF1: number | null
}

export function selectHeadlineMetrics(rows: AblationRow[]): HeadlineMetrics {
  const servedA = rows.find(
    (row) => row.nivel === "A" && row.status === "final" && row.nota === "Configuración servida",
  )
  const servedB = rows.find(
    (row) => row.nivel === "B" && row.status === "final" && row.nota === "Configuración servida",
  )

  return {
    recallAt5: servedA?.report?.retrieval.recall_at_5 ?? null,
    abstentionF1: servedB?.report?.abstention?.f1 ?? null,
  }
}
