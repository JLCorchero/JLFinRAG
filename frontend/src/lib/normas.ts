import type { components } from "@/api/schema"

type Norma = components["schemas"]["Norma"]

// Mismas etiquetas cortas que las citas (docs/corpus/catalog.yaml, short_label). El tipo
// Record<Norma, string> (con `satisfies`) hace que tsc falle si el enum del esquema cambia:
// falta una etiqueta si gana una norma, o sobra una clave si la pierde.
const NORMA_LABELS = {
  AI_ACT: "Reglamento IA",
  DORA: "DORA",
  MICA: "MiCA",
  DORA_RTS_ICT_RISK: "RTS DORA 2024/1774",
  DORA_RTS_INCIDENTS: "RTS DORA 2024/1772",
  DORA_RTS_ICT_CONTRACTS: "RTS DORA 2024/1773",
  MICA_RTS_CASP_AUTH: "RTS MiCA 2025/305",
  BDE_CIRCULAR_2_2016: "CBE 2/2016",
  BDE_CIRCULAR_5_2012: "CBE 5/2012",
  BDE_CIRCULAR_1_2026: "CBE 1/2026",
} satisfies Record<Norma, string>

// Orden de presentación en los filtros. Las claves del mapa son el enum (sin importar el JSON de OpenAPI
// en runtime, para no meter el esquema completo en el bundle).
export const NORMA_OPTIONS = Object.keys(NORMA_LABELS) as Norma[]

export function normaLabel(norma: Norma): string {
  return NORMA_LABELS[norma]
}
