import type { AblationRow } from "@/api/types"

export type HeadlineMetrics = {
  recallAt5: number | null
  abstentionF1: number | null
}

export function selectHeadlineMetrics(_rows: AblationRow[]): HeadlineMetrics {
  return { recallAt5: null, abstentionF1: null }
}
