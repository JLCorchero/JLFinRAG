import { act, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { FinRAGResponse } from "@/api/types"
import { ChatPanel } from "@/components/ChatPanel"
import type { QueryState } from "@/lib/queryState"
import { readFixture } from "@/test/readFixture"

const answered = readFixture<FinRAGResponse>("answered.json")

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

  it("muestra transparencia y acción de consulta en vivo solo para una respuesta grabada", () => {
    const onRetry = vi.fn()
    const state: QueryState = {
      kind: "answered",
      response: answered,
      recorded: { recordedAt: "2026-12-07T11:39:14.305567Z" },
    }
    const props = {
      mode: "hybrid_rerank" as const,
      normas: [],
      onCitationSelect: vi.fn(),
      onModeChange: vi.fn(),
      onNormasChange: vi.fn(),
      onQueryChange: vi.fn(),
      onRetry,
      onSend: vi.fn(),
      query: "",
      selectedCitationId: null,
      state,
    }
    const { rerender } = render(<ChatPanel {...props} />)

    expect(screen.getByText(/Respuesta grabada del sistema real/)).toBeTruthy()
    expect(screen.getByText(/7 dic 2026/)).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "Repetir en vivo (~20 s)" }))
    expect(onRetry).toHaveBeenCalledOnce()

    rerender(<ChatPanel {...props} state={{ kind: "answered", response: answered }} />)
    expect(screen.queryByText(/Respuesta grabada del sistema real/)).toBeNull()
    expect(screen.queryByRole("button", { name: "Repetir en vivo (~20 s)" })).toBeNull()
  })
})

function actAdvanceTimers(milliseconds: number): void {
  act(() => vi.advanceTimersByTime(milliseconds))
}
