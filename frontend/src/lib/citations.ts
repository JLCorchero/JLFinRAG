import type { Citation, FinRAGResponse } from "@/api/types"

export type CitationChip = { citationId: string; label: string; citation: Citation }

export type AnswerView = {
  segments: Array<{ text: string; chips: CitationChip[] }>
  unresolvedIds: string[]
}

export function buildAnswerView(response: FinRAGResponse): AnswerView {
  if (response.status === "abstained") return { segments: [], unresolvedIds: [] }

  const citations = new Map((response.citations ?? []).map((citation) => [citation.citation_id, citation]))
  const unresolved = new Set<string>()
  const segments = (response.claims ?? []).map((claim) => {
    const chips: CitationChip[] = []
    for (const citationId of claim.citation_ids) {
      const citation = citations.get(citationId)
      if (citation) {
        chips.push({ citationId, label: `[${citation.label}]`, citation })
      } else {
        unresolved.add(citationId)
      }
    }
    return { text: claim.text, chips }
  })

  return { segments, unresolvedIds: [...unresolved] }
}
