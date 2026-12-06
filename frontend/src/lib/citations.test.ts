import { describe, expect, it } from "vitest"

import type { FinRAGResponse } from "@/api/types"
import { buildAnswerView } from "@/lib/citations"
import { readFixture } from "@/test/readFixture"

const answered = readFixture<FinRAGResponse>("answered.json")

describe("construcción de respuesta con citas", () => {
  it("crea chips desde claims y citations con etiquetas de artículo", () => {
    const view = buildAnswerView(answered)
    const citations = new Map(answered.citations?.map((citation) => [citation.citation_id, citation]))
    const chips = view.segments.flatMap((segment) => segment.chips)

    expect(view.unresolvedIds).toEqual([])
    expect(chips.length).toBeGreaterThan(0)
    for (const chip of chips) {
      expect(citations.get(chip.citationId)).toBe(chip.citation)
      expect(chip.label).toMatch(/^\[[^\]]+ · Art\. [^\]]+\]$/)
    }
  })

  it("no crea chips para IDs ausentes y deduplica unresolvedIds", () => {
    const changed: FinRAGResponse = {
      ...answered,
      claims: [{ ...answered.claims![0]!, citation_ids: [...answered.claims![0]!.citation_ids, "C99", "C99"] }],
    }
    const view = buildAnswerView(changed)

    expect(view.segments.flatMap((segment) => segment.chips).some((chip) => chip.citationId === "C99")).toBe(
      false,
    )
    expect(view.unresolvedIds).toEqual(["C99"])
  })

  it("devuelve segmentos vacíos para una respuesta abstenida", () => {
    const abstained = readFixture<FinRAGResponse>("abstained_low_retrieval_score.json")

    expect(buildAnswerView(abstained).segments).toEqual([])
  })

  it("mantiene invariantes de resolución con 200 casos pseudoaleatorios de semilla fija", () => {
    let seed = 20261207
    const random = (): number => {
      seed |= 0
      seed = (seed + 0x6d2b79f5) | 0
      let value = Math.imul(seed ^ (seed >>> 15), 1 | seed)
      value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value
      return ((value ^ (value >>> 14)) >>> 0) / 4294967296
    }

    for (let caseIndex = 0; caseIndex < 200; caseIndex += 1) {
      const citationCount = 1 + Math.floor(random() * 5)
      const citations = Array.from({ length: citationCount }, (_, index) => ({
        ...answered.citations![0]!,
        citation_id: `C${index + 1}`,
      }))
      const claims = Array.from({ length: 1 + Math.floor(random() * 5) }, (_, index) => {
        const citationIds = Array.from({ length: 1 + Math.floor(random() * 4) }, () =>
          random() < 0.25 ? "C99" : `C${1 + Math.floor(random() * citationCount)}`,
        )
        return { text: `Afirmación ${caseIndex}-${index}`, citation_ids: citationIds }
      })
      const synthetic: FinRAGResponse = { ...answered, citations, claims }
      const view = buildAnswerView(synthetic)
      const chips = view.segments.flatMap((segment) => segment.chips)
      const unresolvedOccurrences = claims.flatMap((claim) => claim.citation_ids).filter(
        (citationId) => !citations.some((citation) => citation.citation_id === citationId),
      )

      expect(chips.every((chip) => citations.some((citation) => citation.citation_id === chip.citationId))).toBe(
        true,
      )
      expect(chips.length + unresolvedOccurrences.length).toBe(
        claims.reduce((total, claim) => total + claim.citation_ids.length, 0),
      )
      expect(new Set(view.unresolvedIds).size).toBe(view.unresolvedIds.length)
    }
  })
})
