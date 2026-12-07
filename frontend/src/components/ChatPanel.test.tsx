import { act, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ChatPanel } from "@/components/ChatPanel"
import type { QueryState } from "@/lib/queryState"

afterEach(() => {
  vi.useRealTimers()
})

describe("aviso de límite de consultas en el chat", () => {
  it("anuncia la cuenta atrás y habilita el envío cuando termina Retry-After", () => {
    vi.useFakeTimers()
    const retryAfterS = 3
    const state: QueryState = {
      kind: "error",
      error: { kind: "rate_limited", retryAfterS },
      query: "consulta limitada",
      retryAfterS,
      retryAt: Date.now() + retryAfterS * 1000,
    }
    render(
      <ChatPanel
        mode="hybrid_rerank"
        normas={[]}
        onCitationSelect={vi.fn()}
        onModeChange={vi.fn()}
        onNormasChange={vi.fn()}
        onQueryChange={vi.fn()}
        onRetry={vi.fn()}
        onSend={vi.fn()}
        query="consulta nueva"
        selectedCitationId={null}
        state={state}
      />,
    )

    expect(screen.getByRole("status").textContent).toMatch(/3 segundos/)
    const submit = screen.getByRole("button", { name: "Consultar" })
    expect((submit as HTMLButtonElement).disabled).toBe(true)

    actAdvanceTimers(3001)

    expect((screen.getByRole("button", { name: "Consultar" }) as HTMLButtonElement).disabled).toBe(
      false,
    )
  })
})

function actAdvanceTimers(milliseconds: number): void {
  act(() => vi.advanceTimersByTime(milliseconds))
}
