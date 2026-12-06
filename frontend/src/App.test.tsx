import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import App from "@/App"

describe("App (placeholder de T5.4)", () => {
  it("muestra las dos columnas de la Fase 5", () => {
    render(<App />)

    expect(screen.getByText("Chat normativo")).toBeTruthy()
    expect(screen.getByText("Inspector de Evidencia")).toBeTruthy()
  })
})
