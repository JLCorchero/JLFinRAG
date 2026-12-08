import { afterEach, describe, expect, it, vi } from "vitest"

import type { FinRAGResponse } from "@/api/types"
import { EXAMPLE_PROMPTS } from "@/lib/examples"
import { readDemo } from "@/test/readDemo"

type DemoRecordingFixture = {
  generated_at: string
  responses: Record<string, FinRAGResponse>
}

type DemoPromptFixture = {
  id: string
  query: string
}

const demoRecording = readDemo<DemoRecordingFixture>("responses.json")
const demoPrompts = readDemo<DemoPromptFixture[]>("prompts.json")

afterEach(() => {
  vi.doUnmock("@/demo/responses.json")
  vi.resetModules()
})

describe("grabaciones precargadas", () => {
  it("mantiene los seis ejemplos alineados por id y query con prompts.json", () => {
    expect(
      EXAMPLE_PROMPTS.map((example) => ({
        id: (example as typeof example & { id?: string }).id,
        query: example.query,
      })),
    ).toEqual(demoPrompts.map(({ id, query }) => ({ id, query })))
  })

  it("carga la respuesta y generated_at solo al solicitarla, y reutiliza el módulo cargado", async () => {
    let importCount = 0
    vi.resetModules()
    vi.doMock("@/demo/responses.json", () => {
      importCount += 1
      return { default: demoRecording }
    })

    const recordings = await import("@/lib/recordings")
    expect(importCount).toBe(0)

    const first = await recordings.getRecordedResponse("dora-tlpt")
    const second = await recordings.getRecordedResponse("dora-tlpt")

    expect(importCount).toBe(1)
    expect(first).toEqual(demoRecording.responses["dora-tlpt"])
    expect(second).toEqual(first)
    expect(await recordings.RECORDED_AT).toBe(demoRecording.generated_at)
  })

  it("devuelve null si el id no está grabado", async () => {
    vi.resetModules()
    vi.doMock("@/demo/responses.json", () => ({ default: demoRecording }))
    const { getRecordedResponse } = await import("@/lib/recordings")

    await expect(getRecordedResponse("id-inexistente")).resolves.toBeNull()
  })

  it("devuelve null y no propaga un fallo del import dinámico", async () => {
    vi.resetModules()
    vi.doMock("@/demo/responses.json", () => {
      throw new Error("fallo simulado al cargar responses.json")
    })
    const { getRecordedResponse } = await import("@/lib/recordings")

    await expect(getRecordedResponse("dora-tlpt")).resolves.toBeNull()
  })
})
