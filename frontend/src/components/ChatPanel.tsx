import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react"

import type { FinRAGResponse, QueryRequest } from "@/api/types"
import { Button } from "@/components/ui/button"
import { ABSTENTION_LABELS, LOADING_STAGES, STAGE_LABELS } from "@/lib/queryState"
import type { QueryState } from "@/lib/queryState"
import { buildAnswerView } from "@/lib/citations"
import { EXAMPLE_PROMPTS } from "@/lib/examples"
import type { ExamplePrompt } from "@/lib/examples"
import { NORMA_OPTIONS, normaLabel } from "@/lib/normas"
import type { components } from "@/api/schema"

type Norma = components["schemas"]["Norma"]

type ChatPanelProps = {
  state: QueryState
  query: string
  normas: Norma[]
  mode: QueryRequest["mode"]
  selectedCitationId: string | null
  onQueryChange: (value: string) => void
  onNormasChange: (value: Norma[]) => void
  onModeChange: (value: QueryRequest["mode"]) => void
  onCitationSelect: (id: string) => void
  onSend: (query: string) => void
  onRetry: () => void
  onExample?: (example: ExamplePrompt) => void
  retryAt?: number | null
}

export function ChatPanel({
  state,
  query,
  normas,
  mode,
  selectedCitationId,
  onQueryChange,
  onNormasChange,
  onModeChange,
  onCitationSelect,
  onSend,
  onRetry,
  onExample,
  retryAt: retryAtOverride,
}: ChatPanelProps) {
  const [now, setNow] = useState(Date.now)
  const retryAt = retryAtOverride !== undefined
    ? retryAtOverride
    : state.kind === "error" && state.error.kind === "rate_limited"
      ? state.retryAt ?? null
      : null

  useEffect(() => {
    if (retryAt === null) return
    setNow(Date.now())
    const intervalId = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(intervalId)
  }, [retryAt])

  const rateLimitSeconds =
    retryAt === null ? 0 : Math.max(0, Math.ceil((retryAt - now) / 1000))
  const canSubmit = Boolean(query.trim()) && rateLimitSeconds === 0

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (canSubmit) onSend(query)
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && canSubmit) {
      event.preventDefault()
      onSend(query)
    }
  }

  const useExample = (example: ExamplePrompt) => {
    if (onExample) {
      onQueryChange(example.query)
      onExample(example)
      return
    }
    if (rateLimitSeconds > 0) return
    onQueryChange(example.query)
    onSend(example.query)
  }

  const recorded =
    (state.kind === "answered" || state.kind === "abstained") && state.recorded
      ? state.recorded
      : null

  return (
    <div className="space-y-6 p-4 sm:p-6">
      <form className="space-y-5" onSubmit={handleSubmit}>
        <div>
          <label className="field-label" htmlFor="consulta">
            ¿Qué necesitas comprobar?
          </label>
          <textarea
            className="query-input mt-2"
            id="consulta"
            maxLength={2000}
            onChange={(event) => onQueryChange(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Formula una pregunta sobre las normas del corpus…"
            rows={4}
            value={query}
          />
          <div className="mt-2 flex items-center justify-between gap-3 text-xs text-[#526561]">
            <span>Ctrl/Cmd + Enter para consultar</span>
            <span aria-live="polite">{query.length}/2000</span>
          </div>
        </div>

        <fieldset>
          <legend className="field-label">Filtrar por normativa</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {NORMA_OPTIONS.map((norma) => {
              const active = normas.includes(norma)
              return (
                <button
                  aria-pressed={active}
                  className={`filter-chip ${active ? "filter-chip-active" : ""}`}
                  key={norma}
                  onClick={() =>
                    onNormasChange(
                      active ? normas.filter((item) => item !== norma) : [...normas, norma],
                    )
                  }
                  type="button"
                >
                  {normaLabel(norma)}
                </button>
              )
            })}
          </div>
        </fieldset>

        <div className="flex flex-col gap-3 border-t border-[#e1e8e5] pt-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0">
            <label className="field-label" htmlFor="modo-recuperacion">
              Modo de búsqueda
            </label>
            <select
              className="mode-select mt-2"
              id="modo-recuperacion"
              onChange={(event) => onModeChange(event.target.value as QueryRequest["mode"])}
              value={mode}
            >
              <option value="hybrid_rerank">Híbrida + reranker</option>
              <option value="hybrid">Híbrida</option>
              <option value="dense">Solo densa</option>
            </select>
            <p className="mt-2 max-w-md text-xs leading-5 text-[#526561]">
              Solo la búsqueda con reranker aplica el umbral de abstención τ.
            </p>
          </div>
          <Button className="min-h-11 w-full px-5 sm:w-auto" disabled={!canSubmit} type="submit">
            Consultar
            <svg aria-hidden="true" className="ml-1 size-4" fill="none" viewBox="0 0 20 20">
              <path d="M4 10h12m-5-5 5 5-5 5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" />
            </svg>
          </Button>
        </div>
      </form>

      {recorded && (
        <div className="flex flex-col gap-3 rounded-md border border-[#c7d7d0] bg-[#f3f8f5] px-3 py-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm font-medium leading-5 text-[#294441]">
            Respuesta grabada del sistema real · {formatRecordedDate(recorded.recordedAt)}
          </p>
          <Button
            className="min-h-10 shrink-0 px-3"
            disabled={rateLimitSeconds > 0}
            onClick={onRetry}
            type="button"
            variant="outline"
          >
            Repetir en vivo (~20 s)
          </Button>
        </div>
      )}

      <div className="border-t border-[#e1e8e5] pt-5">
        <h3 className="field-label">Preguntas de ejemplo</h3>
        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLE_PROMPTS.map((example) => (
            <button
              className="example-prompt"
              key={example.label}
              onClick={() => useExample(example)}
              type="button"
            >
              <span>{example.label}</span>
              {example.marker && <span className="example-marker">{example.marker}</span>}
            </button>
          ))}
        </div>
      </div>

      <QueryResult
        onCitationSelect={onCitationSelect}
        onRetry={onRetry}
        rateLimitSeconds={rateLimitSeconds}
        selectedCitationId={selectedCitationId}
        state={state}
      />
    </div>
  )
}

function QueryResult({
  state,
  selectedCitationId,
  onCitationSelect,
  onRetry,
  rateLimitSeconds,
}: Pick<ChatPanelProps, "state" | "selectedCitationId" | "onCitationSelect" | "onRetry"> & {
  rateLimitSeconds: number
}) {
  if (state.kind === "idle") return null

  if (state.kind === "loading") {
    const currentIndex = LOADING_STAGES.findIndex(({ stage }) => stage === state.stage)
    return (
      <div aria-live="polite" className="loading-card" role="status">
        <div className="flex items-center gap-3">
          <span aria-hidden="true" className="loading-mark" />
          <div>
            <p className="font-semibold">{STAGE_LABELS[state.stage]}</p>
            <p className="mt-1 text-xs text-[#526561]">El progreso por etapas es estimado.</p>
          </div>
        </div>
        <ol aria-label="Etapas de la consulta" className="stage-list">
          {LOADING_STAGES.map(({ stage }, index) => (
            <li aria-current={index === currentIndex ? "step" : undefined} key={stage}>
              <span aria-hidden="true" className={index <= currentIndex ? "stage-dot stage-dot-active" : "stage-dot"} />
              {STAGE_LABELS[stage].replace("…", "")}
            </li>
          ))}
        </ol>
      </div>
    )
  }

  if (state.kind === "answered") {
    return (
      <AnsweredResult
        onCitationSelect={onCitationSelect}
        selectedCitationId={selectedCitationId}
        response={state.response}
      />
    )
  }

  if (state.kind === "abstained") {
    const trace = state.response.retrieval_trace
    return (
      <div className="abstention-card" role="status">
        <div className="flex items-start gap-3">
          <svg aria-hidden="true" className="mt-0.5 size-6 shrink-0" fill="none" viewBox="0 0 24 24">
            <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.7" />
            <path d="M12 7.5v5m0 3.5h.01" stroke="currentColor" strokeLinecap="round" strokeWidth="2" />
          </svg>
          <div>
            <h3 className="text-lg font-semibold">No lo sé</h3>
            <p className="mt-1 text-sm leading-6">{ABSTENTION_LABELS[state.reason]}</p>
            {state.reason === "low_retrieval_score" && (
              <p className="mt-3 rounded-md bg-white/70 px-3 py-2 text-sm font-medium">
                máximo {formatScore(trace.max_rerank_score)} &lt; τ {formatScore(trace.tau)}
              </p>
            )}
          </div>
        </div>
      </div>
    )
  }

  if (state.error.kind === "rate_limited") {
    return (
      <div className="error-card" role="status">
        <p className="font-semibold">
          {rateLimitSeconds > 0
            ? `Has alcanzado el límite de consultas. Inténtalo de nuevo en ${rateLimitSeconds} ${rateLimitSeconds === 1 ? "segundo" : "segundos"}.`
            : "El límite de consultas ha expirado. Ya puedes enviar otra consulta."}
        </p>
      </div>
    )
  }

  const errorMessage =
    state.error.kind === "unavailable"
      ? state.error.message
      : state.error.kind === "validation"
        ? "La consulta no es válida"
        : state.error.kind === "network" ||
            (state.error.kind === "unexpected" && state.error.status >= 500)
          ? "No se pudo conectar con el servidor"
          : "No se pudo completar la consulta"

  return (
    <div className="error-card" role="alert">
      <p className="font-semibold">{errorMessage}</p>
      <Button className="mt-3 min-h-10" onClick={onRetry} type="button" variant="outline">
        Reintentar
      </Button>
    </div>
  )
}

function AnsweredResult({
  response,
  selectedCitationId,
  onCitationSelect,
}: {
  response: FinRAGResponse
  selectedCitationId: string | null
  onCitationSelect: (id: string) => void
}) {
  const answer = buildAnswerView(response)
  return (
    <article aria-label="Respuesta verificada" className="answer-card">
      <div className="answer-heading">
        <span aria-hidden="true" className="answer-check">
          ✓
        </span>
        <h3 className="font-semibold">Respuesta respaldada</h3>
      </div>
      <div className="mt-4 space-y-4">
        {answer.segments.map((segment, index) => (
          <div key={`${segment.text}-${index}`}>
            <p className="text-[0.95rem] leading-7 text-[#203c3d]">{segment.text}</p>
            {segment.chips.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {segment.chips.map((chip) => (
                  <button
                    aria-pressed={selectedCitationId === chip.citationId}
                    className="citation-chip"
                    key={chip.citationId}
                    onClick={() => onCitationSelect(chip.citationId)}
                    type="button"
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
      {answer.unresolvedIds.length > 0 && (
        <p className="mt-4 text-xs text-[#526561]">
          {answer.unresolvedIds.length} referencias no resueltas se han omitido.
        </p>
      )}
      <p className="mt-5 border-t border-[#e1e8e5] pt-3 text-xs text-[#526561]">
        Proveedor: {response.llm_provider ?? "—"} · Modelo: {response.llm_model ?? "—"}
      </p>
    </article>
  )
}

function formatScore(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(3)
}

function formatRecordedDate(value: string): string {
  return new Intl.DateTimeFormat("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
  })
    .format(new Date(value))
    .replace(/\./g, "")
}
