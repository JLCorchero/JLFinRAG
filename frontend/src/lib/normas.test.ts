import { describe, expect, it } from "vitest"

import { NORMA_OPTIONS, normaLabel } from "@/lib/normas"

describe("NORMA_OPTIONS", () => {
  it("contiene las 10 normas del corpus, sin duplicados, e incluye DORA", () => {
    expect(NORMA_OPTIONS).toHaveLength(10)
    expect(new Set(NORMA_OPTIONS).size).toBe(10)
    expect(NORMA_OPTIONS).toContain("DORA")
  })

  it("tiene etiqueta para cada norma", () => {
    for (const norma of NORMA_OPTIONS) {
      expect(normaLabel(norma).length).toBeGreaterThan(0)
    }
  })
})
