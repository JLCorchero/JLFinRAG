import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import type { AblationRow, FinRAGResponse } from "@/api/types"
import App from "@/App"
import { readDemo } from "@/test/readDemo"

type DemoRecordingFixture = {
  generated_at: string
  responses: Record<string, FinRAGResponse>
}

const recording = readDemo<DemoRecordingFixture>("responses.json")
const evalRows = readDemo<AblationRow[]>("eval_summary.json")
const doraRecording = recording.responses["dora-tlpt"]!

const { getRecordedResponseMock } = vi.hoisted(() => ({
  getRecordedResponseMock: vi.fn(),
}))

vi.mock("@/lib/recordings", () => ({
  RECORDED_AT: "2026-12-07T11:39:14.305567Z",
  getRecordedResponse: getRecordedResponseMock,
}))

beforeEach(() => {
  getRecordedResponseMock.mockClear()
})

function apiResponse(payload: unknown, status = 200): Response {
  return {
    ok: status === 200,
    status,
    headers: new Headers(status === 429 ? { "Retry-After": "60" } : undefined),
    json: async () => payload,
  } as Response
}

function queryCallCount(fetchImpl: ReturnType<typeof vi.fn<typeof fetch>>): number {
  return fetchImpl.mock.calls.filter(([input]) => String(input) === "/api/query").length
}

describe("primera impresión de la demo grabada", () => {
  it("al abrir precarga dora-tlpt, muestra la insignia y selecciona su primera cita", async () => {
    getRecordedResponseMock.mockResolvedValue(doraRecording)
    const fetchImpl = vi.fn<typeof fetch>(async () => apiResponse(evalRows))
    render(<App fetchImpl={fetchImpl} />)

    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledWith("dora-tlpt"))
    expect(await screen.findByRole("article", { name: "Cita seleccionada" })).toBeTruthy()
    expect(screen.getByRole("article", { name: "Cita seleccionada" }).querySelector("blockquote")?.textContent).toContain(
      "al menos cada tres años",
    )
    expect(screen.getByText(/Respuesta grabada del sistema real/).textContent).toMatch(/7 dic 2026/)
    // Los tiempos de la grabación no son representativos del Space: no se muestran.
    expect(screen.queryByLabelText("Latencia de recuperación")).toBeNull()
    expect(screen.getByRole("table")).toBeTruthy()
    expect(queryCallCount(fetchImpl)).toBe(0)
  })

  it("si no hay grabación disponible, arranca en idle sin consulta de red", async () => {
    getRecordedResponseMock.mockResolvedValue(null)
    const fetchImpl = vi.fn<typeof fetch>(async () => apiResponse(evalRows))
    render(<App fetchImpl={fetchImpl} />)

    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledWith("dora-tlpt"))
    expect(within(screen.getByRole("region", { name: "Chat normativo" })).queryByRole("status")).toBeNull()
    expect(screen.getByText("La evidencia aparecerá aquí")).toBeTruthy()
    expect(queryCallCount(fetchImpl)).toBe(0)
  })

  it("usa la grabación al pulsar un ejemplo aunque haya un Retry-After activo", async () => {
    getRecordedResponseMock.mockResolvedValue(doraRecording)
    const fetchImpl = vi.fn<typeof fetch>(async (input) =>
      String(input) === "/api/query"
        ? apiResponse({ detail: "Límite alcanzado", retry_after_s: 60 }, 429)
        : apiResponse(evalRows),
    )
    render(<App fetchImpl={fetchImpl} />)
    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledWith("dora-tlpt"))
    expect(await screen.findByText(/Respuesta grabada del sistema real/)).toBeTruthy()
    const textarea = screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" })

    fireEvent.change(textarea, { target: { value: "consulta que activa el límite" } })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    expect(await screen.findByText(/Has alcanzado el límite de consultas/)).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "DORA · TLPT" }))

    expect(await screen.findByRole("article", { name: "Cita seleccionada" })).toBeTruthy()
    expect(screen.getByRole("article", { name: "Cita seleccionada" }).querySelector("blockquote")?.textContent).toContain(
      "al menos cada tres años",
    )
    expect(queryCallCount(fetchImpl)).toBe(1)
    expect(screen.getByText(/Respuesta grabada del sistema real/)).toBeTruthy()
    const liveButton = screen.getByRole("button", { name: "Repetir en vivo (~20 s)" }) as HTMLButtonElement
    expect(liveButton.disabled).toBe(true)
    fireEvent.click(liveButton)
    expect(queryCallCount(fetchImpl)).toBe(1)
  })

  it("Repetir en vivo lanza la consulta real con la pregunta grabada y retira la insignia", async () => {
    getRecordedResponseMock.mockResolvedValue(doraRecording)
    const fetchImpl = vi.fn<typeof fetch>(async (input) =>
      String(input) === "/api/query" ? apiResponse(doraRecording) : apiResponse(evalRows),
    )
    render(<App fetchImpl={fetchImpl} />)
    fireEvent.click(await screen.findByRole("button", { name: "Repetir en vivo (~20 s)" }))

    await waitFor(() => expect(queryCallCount(fetchImpl)).toBe(1))
    const call = fetchImpl.mock.calls.find(([input]) => String(input) === "/api/query")
    expect(JSON.parse(String(call?.[1]?.body)).query).toBe(doraRecording.query)
    expect(await screen.findByRole("heading", { name: "Respuesta respaldada" })).toBeTruthy()
    expect(screen.queryByText(/Respuesta grabada del sistema real/)).toBeNull()
    expect(screen.getByLabelText("Latencia de recuperación")).toBeTruthy()
  })

  it("una grabación de ejemplo que llega tarde no pisa una consulta en vivo posterior", async () => {
    let resolveChip!: (value: FinRAGResponse | null) => void
    getRecordedResponseMock.mockImplementation((id: string) =>
      id === "dora-tlpt" && getRecordedResponseMock.mock.calls.length === 1
        ? Promise.resolve(null)
        : new Promise<FinRAGResponse | null>((resolve) => {
            resolveChip = resolve
          }),
    )
    const fetchImpl = vi.fn<typeof fetch>((input) =>
      String(input) === "/api/query"
        ? new Promise<Response>(() => {})
        : Promise.resolve(apiResponse(evalRows)),
    )
    render(<App fetchImpl={fetchImpl} />)
    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledTimes(1))

    fireEvent.click(screen.getByRole("button", { name: "DORA · TLPT" }))
    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledTimes(2))
    fireEvent.change(screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" }), {
      target: { value: "consulta en vivo posterior" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))
    await waitFor(() => expect(queryCallCount(fetchImpl)).toBe(1))
    const chat = screen.getByRole("region", { name: "Chat normativo" })
    expect(chat.querySelector(".loading-card")).toBeTruthy()

    await act(async () => {
      resolveChip(doraRecording)
      await Promise.resolve()
    })
    expect(screen.queryByText(/Respuesta grabada del sistema real/)).toBeNull()
    expect(chat.querySelector(".loading-card")).toBeTruthy()
  })

  it("una pregunta escrita idéntica al ejemplo se consulta en vivo, no como grabación", async () => {
    getRecordedResponseMock.mockResolvedValue(doraRecording)
    const liveResponse = {
      ...doraRecording,
      query: doraRecording.query,
    }
    const fetchImpl = vi.fn<typeof fetch>(async (input) =>
      String(input) === "/api/query" ? apiResponse(liveResponse) : apiResponse(evalRows),
    )
    render(<App fetchImpl={fetchImpl} />)
    await waitFor(() => expect(getRecordedResponseMock).toHaveBeenCalledWith("dora-tlpt"))
    const textarea = screen.getByRole("textbox", { name: "¿Qué necesitas comprobar?" })

    fireEvent.change(textarea, { target: { value: doraRecording.query } })
    fireEvent.click(screen.getByRole("button", { name: "Consultar" }))

    await waitFor(() => expect(queryCallCount(fetchImpl)).toBe(1))
    const liveCall = fetchImpl.mock.calls.find(([input]) => String(input) === "/api/query")
    expect(JSON.parse(String(liveCall?.[1]?.body)).query).toBe(doraRecording.query)
    expect(await screen.findByRole("heading", { name: "Respuesta respaldada" })).toBeTruthy()
    expect(screen.queryByText(/Respuesta grabada del sistema real/)).toBeNull()
  })
})
