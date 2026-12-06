import { cleanup } from "@testing-library/react"
import { afterEach } from "vitest"

// Vitest no expone los globales de Testing Library: limpiamos el DOM explícitamente.
afterEach(() => {
  cleanup()
})
