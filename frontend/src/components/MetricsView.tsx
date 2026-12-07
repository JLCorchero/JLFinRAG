import { useEffect, useRef, useState } from "react"

import { getEvalSummary } from "@/api/client"
import type { AblationRow } from "@/api/types"

type MetricsViewProps = {
  fetchImpl?: typeof fetch
}

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; rows: AblationRow[] }

const METRIC_COLUMNS = [
  "Recall@5",
  "MRR",
  "NDCG@5",
  "Faithfulness",
  "Answer Relevancy",
  "Citation P",
  "Citation R",
  "Abstention F1",
  "Latencia p50",
  "Latencia p95",
] as const

const SUPERSCRIPT = ["⁰", "¹", "²", "³", "⁴", "⁵", "⁶", "⁷", "⁸", "⁹"]

function formatRatio(value: number | null | undefined): string {
  return typeof value === "number" ? value.toFixed(3) : "—"
}

function formatSeconds(ms: number | null | undefined): string {
  return typeof ms === "number" ? (ms / 1000).toFixed(1) : "—"
}

// Las notas se numeran con superíndices Unicode: así la fila incompleta no muestra dígitos.
function superscript(n: number): string {
  return String(n)
    .split("")
    .map((digit) => SUPERSCRIPT[Number(digit)])
    .join("")
}

function errorMessage(error: { kind: string; message?: string }): string {
  return error.kind === "unavailable" && error.message
    ? error.message
    : "No se pudieron cargar las métricas."
}

function MetricsTable({ nivel, rows }: { nivel: "A" | "B"; rows: AblationRow[] }) {
  const notes = rows.filter((row) => row.nota)
  const noteNumber = (row: AblationRow) => notes.indexOf(row) + 1

  return (
    <div
      aria-label={`Tabla del nivel ${nivel}, desplazable horizontalmente`}
      className="overflow-x-auto rounded-md border border-[#d5dfdc]"
      role="region"
      tabIndex={0}
    >
      <table className="min-w-full border-collapse text-left text-sm tabular-nums">
        <caption className="px-3 py-2 text-left text-sm font-semibold text-[#183238]">
          Nivel {nivel}
        </caption>
        <thead className="bg-[#f3f6f4] text-xs text-[#526561]">
          <tr>
            <th className="px-3 py-2 font-semibold" scope="col">
              Fila
            </th>
            <th className="px-3 py-2 font-semibold" scope="col">
              Configuración
            </th>
            {METRIC_COLUMNS.map((column) => (
              <th className="px-3 py-2 text-right font-semibold" key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const report = row.report
            const marker = row.nota ? (
              <a
                className="text-[#287267] underline-offset-2 hover:underline"
                href={`#nota-${nivel}-${noteNumber(row)}`}
              >
                {superscript(noteNumber(row))}
              </a>
            ) : null

            return (
              <tr className="border-t border-[#e4ebe8] align-top" key={`${row.nivel}-${row.fila}`}>
                <th className="px-3 py-2 font-mono text-xs font-semibold" scope="row">
                  {row.fila}
                  {marker && <sup className="ml-0.5">{marker}</sup>}
                </th>
                <td className="px-3 py-2">
                  <span className="font-medium text-[#183238]">{row.etiqueta}</span>
                  {report && (
                    <span className="mt-0.5 block text-xs text-[#526561]">
                      {[
                        report.mode,
                        report.reranker_model,
                        report.reranker_backend,
                        report.llm_model,
                      ]
                        .filter((value): value is string => Boolean(value))
                        .join(" · ")}
                    </span>
                  )}
                </td>
                {report ? (
                  <>
                    <td className="px-3 py-2 text-right">{formatRatio(report.retrieval.recall_at_5)}</td>
                    <td className="px-3 py-2 text-right">{formatRatio(report.retrieval.mrr)}</td>
                    <td className="px-3 py-2 text-right">{formatRatio(report.retrieval.ndcg_at_5)}</td>
                    <td className="px-3 py-2 text-right">
                      {formatRatio(report.generation?.faithfulness)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {formatRatio(report.generation?.answer_relevancy)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {formatRatio(report.generation?.citation_precision)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {formatRatio(report.generation?.citation_recall)}
                    </td>
                    <td className="px-3 py-2 text-right">{formatRatio(report.abstention?.f1)}</td>
                    <td className="px-3 py-2 text-right">{formatSeconds(report.latency?.p50_ms)}</td>
                    <td className="px-3 py-2 text-right">{formatSeconds(report.latency?.p95_ms)}</td>
                  </>
                ) : (
                  <td className="px-3 py-2 text-center italic text-[#526561]" colSpan={METRIC_COLUMNS.length}>
                    pendiente
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
      {notes.length > 0 && (
        <ol className="space-y-1 border-t border-[#e4ebe8] px-3 py-2 text-xs text-[#526561]">
          {notes.map((row) => (
            <li id={`nota-${nivel}-${noteNumber(row)}`} key={`${row.nivel}-${row.fila}`}>
              {row.nota}
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

export function MetricsView({ fetchImpl }: MetricsViewProps) {
  const [state, setState] = useState<LoadState>({ kind: "loading" })
  const started = useRef(false)

  const load = async () => {
    setState({ kind: "loading" })
    const result = await getEvalSummary({ fetchImpl })
    if (result.ok) {
      setState({ kind: "ready", rows: result.data })
    } else {
      setState({ kind: "error", message: errorMessage(result.error) })
    }
  }

  // Primera carga al montar: el ref evita que StrictMode duplique la petición.
  useEffect(() => {
    if (started.current) return
    started.current = true
    void load()
  }, [])

  if (state.kind === "loading") {
    return (
      <p role="status" className="px-5 py-6 text-sm text-[#526561]">
        Cargando métricas…
      </p>
    )
  }

  if (state.kind === "error") {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 px-5 py-6 text-sm text-[#8a2f2f]">
        <span>{state.message}</span>
        <button
          className="rounded-md border border-[#287267] px-3 py-1.5 font-medium text-[#287267] hover:bg-[#eef5f3]"
          onClick={() => void load()}
          type="button"
        >
          Reintentar
        </button>
      </div>
    )
  }

  const rowsA = state.rows.filter((row) => row.nivel === "A")
  const rowsB = state.rows.filter((row) => row.nivel === "B")
  const firstFinal = state.rows.find((row) => row.status === "final" && row.report)?.report

  return (
    <div className="space-y-6 px-5 py-5">
      {rowsA.length > 0 && <MetricsTable nivel="A" rows={rowsA} />}
      {rowsB.length > 0 && <MetricsTable nivel="B" rows={rowsB} />}
      {state.rows.length === 0 && (
        <p className="text-sm text-[#526561]">No hay filas en el resumen de evaluación.</p>
      )}
      <footer className="space-y-1 border-t border-[#e4ebe8] pt-3 text-xs text-[#526561]">
        {firstFinal && (
          <p>
            Dataset {firstFinal.dataset_version} · split {firstFinal.split} · {firstFinal.n_cases} casos
          </p>
        )}
        <p>Fuente: eval/reports (informes FINAL)</p>
      </footer>
    </div>
  )
}
