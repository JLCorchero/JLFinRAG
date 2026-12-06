import type { Citation, FinRAGResponse } from "@/api/types"

export type CitationChip = { citationId: string; label: string; citation: Citation }

export type AnswerView = {
  segments: Array<{ text: string; chips: CitationChip[] }>
  unresolvedIds: string[]
}

export function buildAnswerView(_response: FinRAGResponse): AnswerView {
  return { segments: [], unresolvedIds: [] }
}
