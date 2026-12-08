import type { Citation, FinRAGResponse } from "@/api/types"
import type { components } from "@/api/schema"

type RetrievedChunk = components["schemas"]["RetrievedChunk"]

type EvidenceInspectorProps = {
  citation: Citation | null
  response: FinRAGResponse | null
  selectedChunkId: string | null
  /** Oculta las latencias: en una respuesta grabada no representan el servicio en vivo. */
  hideLatency?: boolean
}

// Defensa en profundidad: solo se enlazan URLs http(s); cualquier otro esquema
// (javascript:, data:, vbscript:...) devuelve null y no se renderiza como enlace.
export function safeExternalUrl(raw: string): string | null {
  try {
    const url = new URL(raw)
    return url.protocol === "https:" || url.protocol === "http:" ? raw : null
  } catch {
    return null
  }
}

export function EvidenceInspector({
  citation,
  response,
  selectedChunkId,
  hideLatency = false,
}: EvidenceInspectorProps) {
  const officialHref = citation ? safeExternalUrl(citation.url_oficial) : null

  if (!response) {
    return (
      <div className="empty-inspector">
        <svg aria-hidden="true" className="size-8 text-[#287267]" fill="none" viewBox="0 0 32 32">
          <path d="M8 5.5h11l5 5V26H8z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
          <path d="M19 5.5v5h5M12 16h8m-8 4h8" stroke="currentColor" strokeLinecap="round" strokeWidth="1.5" />
        </svg>
        <h3 className="mt-4 font-semibold">La evidencia aparecerá aquí</h3>
        <p className="mt-2 max-w-xs text-sm leading-6 text-[#526561]">
          Envía una consulta para revisar el texto oficial y cómo se recuperó.
        </p>
      </div>
    )
  }

  return (
    <div className="divide-y divide-[#e1e8e5]">
      <div className="p-4 sm:p-6">
        {citation ? (
          <article aria-label="Cita seleccionada">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="citation-label">{citation.label}</span>
              {officialHref ? (
                <a
                  className="official-link"
                  href={officialHref}
                  rel="noopener noreferrer"
                  target="_blank"
                >
                  Ver en fuente oficial
                  <svg aria-hidden="true" className="size-3.5" fill="none" viewBox="0 0 16 16">
                    <path d="M6 3h7v7m0-7L6 10m3-4H3v7h7v-3" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.4" />
                  </svg>
                </a>
              ) : (
                <span className="gate-note">Enlace oficial no disponible</span>
              )}
            </div>
            <blockquote className="evidence-text mt-4">{citation.text}</blockquote>
          </article>
        ) : (
          <div className="empty-citation">
            <h3 className="font-semibold">Sin cita seleccionada</h3>
            <p className="mt-1 text-sm leading-6 text-[#526561]">
              Esta respuesta no incluye referencias citables. La traza de recuperación sigue disponible.
            </p>
          </div>
        )}
      </div>
      <RetrievalTracePanel
        hideLatency={hideLatency}
        response={response}
        selectedChunkId={selectedChunkId}
      />
    </div>
  )
}

export function RetrievalTracePanel({
  response,
  selectedChunkId,
  hideLatency = false,
}: {
  response: FinRAGResponse
  selectedChunkId: string | null
  hideLatency?: boolean
}) {
  const { retrieval_trace: trace } = response
  const tau = trace.tau

  return (
    <section aria-labelledby="titulo-traza" className="p-4 sm:p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="section-kicker">Recuperación</p>
          <h3 className="mt-1 text-base font-semibold" id="titulo-traza">
            Traza de evidencia
          </h3>
        </div>
        {tau == null ? (
          <span className="gate-note">Modo sin gate τ</span>
        ) : (
          <span className="gate-note">
            <span aria-hidden="true" className="tau-swatch" />
            τ = {formatScore(tau)} · máximo {formatScore(trace.max_rerank_score)}
          </span>
        )}
      </div>

      <div
        aria-label={`Puntuaciones del reranker por fragmento${tau == null ? ", sin gate tau" : `, umbral tau ${formatScore(tau)}`}`}
        className="score-chart mt-5"
        role="list"
      >
        {trace.final.length === 0 ? (
          <p className="py-4 text-sm text-[#526561]">No se recuperaron fragmentos finales.</p>
        ) : (
          trace.final.map((item) => {
            const score = item.rerank_score
            const selected = item.chunk.chunk_id === selectedChunkId
            return (
              <div
                aria-label={`${item.chunk.citation_label}: score ${formatScore(score)}${selected ? ", cita seleccionada" : ""}`}
                className={`score-row ${selected ? "score-row-selected" : ""}`}
                key={item.chunk.chunk_id}
                role="listitem"
              >
                <span className="score-label">{item.chunk.citation_label}</span>
                <div className="score-track">
                  <div
                    className={`score-fill ${selected ? "score-fill-selected" : ""}`}
                    style={{ width: `${score == null ? 0 : clamp(score) * 100}%` }}
                  />
                  {tau != null && (
                    <span
                      aria-hidden="true"
                      className="tau-marker"
                      style={{ left: `${clamp(tau) * 100}%` }}
                    />
                  )}
                </div>
                <span className="score-value">{formatScore(score)}</span>
              </div>
            )
          })
        )}
      </div>

      <div className="trace-table-wrap mt-5">
        <table className="trace-table">
          <caption className="sr-only">Puntuaciones de los fragmentos finales recuperados</caption>
          <thead>
            <tr>
              <th scope="col">Artículo</th>
              <th scope="col">Final</th>
              <th scope="col">Denso</th>
              <th scope="col">Disperso</th>
              <th scope="col">RRF</th>
              <th scope="col">Reranker</th>
            </tr>
          </thead>
          <tbody>
            {trace.final.map((item) => (
              <TraceRow
                item={item}
                key={item.chunk.chunk_id}
                selected={item.chunk.chunk_id === selectedChunkId}
              />
            ))}
            {trace.final.length === 0 && (
              <tr>
                <td className="py-4 text-center text-[#526561]" colSpan={6}>
                  Sin resultados
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {!hideLatency && (
      <div className="latency-list" aria-label="Latencia de recuperación">
        <span>Embeddings <b>{formatSeconds(trace.latencies.embed_ms)}</b></span>
        <span>Búsqueda <b>{formatSeconds(trace.latencies.search_ms)}</b></span>
        <span>Reranker <b>{formatSeconds(trace.latencies.rerank_ms)}</b></span>
        <span>Total <b>{formatSeconds(response.latency_ms)}</b></span>
      </div>
      )}
    </section>
  )
}

function TraceRow({ item, selected }: { item: RetrievedChunk; selected: boolean }) {
  return (
    <tr className={selected ? "trace-row-selected" : undefined}>
      <th scope="row" className="trace-article">
        {item.chunk.citation_label}
      </th>
      <td>{item.final_rank}</td>
      <td>{formatRankScore(item.dense_rank, item.dense_score)}</td>
      <td>{formatRankScore(item.sparse_rank, item.sparse_score)}</td>
      <td>{formatRankScore(item.rrf_rank, item.rrf_score)}</td>
      <td>{formatScore(item.rerank_score)}</td>
    </tr>
  )
}

function formatRankScore(rank: number | null | undefined, score: number | null | undefined): string {
  if (rank == null && score == null) return "—"
  return `${rank ?? "—"} · ${formatScore(score)}`
}

function formatScore(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(3)
}

function formatSeconds(value: number | null | undefined): string {
  return value == null ? "—" : `${(value / 1000).toFixed(1)} s`
}

function clamp(value: number): number {
  return Math.min(1, Math.max(0, value))
}
