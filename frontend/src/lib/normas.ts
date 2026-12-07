import openApiSchema from "../../../docs/api/openapi.json?raw"

import type { components } from "@/api/schema"

type Norma = components["schemas"]["Norma"]

type OpenApiNormaSchema = {
  components?: { schemas?: { Norma?: { enum?: Norma[] } } }
}

const schema = JSON.parse(openApiSchema) as OpenApiNormaSchema
const enumValues = schema.components?.schemas?.Norma?.enum

if (!enumValues) throw new Error("El esquema OpenAPI no define el enum Norma")

export const NORMA_OPTIONS: readonly Norma[] = enumValues

// Mismas etiquetas cortas que las citas (docs/corpus/catalog.yaml, short_label). El tipo
// Record<Norma, string> hace que tsc falle si el enum gana una norma sin etiqueta.
const NORMA_LABELS: Record<Norma, string> = {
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
}

export function normaLabel(norma: Norma): string {
  return NORMA_LABELS[norma]
}
