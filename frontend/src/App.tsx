import { useEffect, useRef, useState, type KeyboardEvent } from "react"

import { getEvalSummary } from "@/api/client"
import type { QueryRequest } from "@/api/types"
import { ChatPanel } from "@/components/ChatPanel"
import { EvidenceInspector } from "@/components/EvidenceInspector"
import { MetricsView } from "@/components/MetricsView"
import { useFinRAGQuery } from "@/hooks/useFinRAGQuery"
import type { components } from "@/api/schema"
import { selectHeadlineMetrics } from "@/lib/headline"
import type { HeadlineMetrics } from "@/lib/headline"
import { NORMA_OPTIONS } from "@/lib/normas"
import { getRecordedResponse, RECORDED_AT } from "@/lib/recordings"
import type { ExamplePrompt } from "@/lib/examples"

type Norma = components["schemas"]["Norma"]

type AppProps = {
  fetchImpl?: typeof fetch
}

type TabId = "consulta" | "metricas"

const TABS: { id: TabId; label: string }[] = [
  { id: "consulta", label: "Consulta" },
  { id: "metricas", label: "Métricas & Ablation" },
]

export default function App({ fetchImpl }: AppProps) {
  const { state, submit, showRecorded, preload, retryAt } = useFinRAGQuery({ fetchImpl })
  const [query, setQuery] = useState("")
  const [normas, setNormas] = useState<Norma[]>([])
  const [mode, setMode] = useState<QueryRequest["mode"]>("hybrid_rerank")
  const [selectedCitationId, setSelectedCitationId] = useState<string | null>(null)
  const [tab, setTab] = useState<TabId>("consulta")
  // La vista de métricas se monta la primera vez que se muestra y luego solo se oculta.
  const [metricsVisited, setMetricsVisited] = useState(false)
  const tabRefs = useRef<Record<TabId, HTMLButtonElement | null>>({ consulta: null, metricas: null })
  const lastRequest = useRef<QueryRequest | null>(null)
  const headlineTimer = useRef<number | null>(null)
  // Cada acción del usuario (consulta o ejemplo) incrementa la secuencia; una
  // grabación que llega tarde solo se aplica si sigue siendo la última acción.
  const actionSeq = useRef(0)
  const mountedRef = useRef(true)
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])
  const [headlineMetrics, setHeadlineMetrics] = useState<HeadlineMetrics>({
    recallAt5: null,
    abstentionF1: null,
  })

  useEffect(() => {
    let mounted = true
    void getRecordedResponse("dora-tlpt").then((recordedResponse) => {
      if (!mounted || !recordedResponse || actionSeq.current !== 0) return
      setSelectedCitationId(null)
      preload(recordedResponse, RECORDED_AT)
    })
    return () => {
      mounted = false
    }
  }, [preload])

  useEffect(() => {
    let mounted = true
    headlineTimer.current = window.setTimeout(() => {
      headlineTimer.current = null
      void getEvalSummary({ fetchImpl }).then((result) => {
        if (!mounted || !result.ok || !Array.isArray(result.data)) return
        setHeadlineMetrics(selectHeadlineMetrics(result.data))
      })
    }, 0)
    return () => {
      mounted = false
      if (headlineTimer.current !== null) window.clearTimeout(headlineTimer.current)
      headlineTimer.current = null
    }
  }, [fetchImpl])

  const cancelPendingHeadlineLoad = () => {
    if (headlineTimer.current === null) return
    window.clearTimeout(headlineTimer.current)
    headlineTimer.current = null
  }

  const selectTab = (id: TabId) => {
    if (id === "metricas") cancelPendingHeadlineLoad()
    setTab(id)
    if (id === "metricas") setMetricsVisited(true)
  }

  const onTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, current: TabId) => {
    const index = TABS.findIndex((item) => item.id === current)
    let next: TabId | null = null
    if (event.key === "ArrowRight") next = TABS[(index + 1) % TABS.length]!.id
    if (event.key === "ArrowLeft") next = TABS[(index - 1 + TABS.length) % TABS.length]!.id
    if (event.key === "Home") next = TABS[0]!.id
    if (event.key === "End") next = TABS[TABS.length - 1]!.id
    if (!next) return
    event.preventDefault()
    selectTab(next)
    tabRefs.current[next]?.focus()
  }

  const sendQuery = (text: string) => {
    actionSeq.current += 1
    cancelPendingHeadlineLoad()
    const request: QueryRequest = { query: text, filters: { normas }, mode }
    lastRequest.current = request
    setSelectedCitationId(null)
    submit(request.query, request.filters, request.mode)
  }

  const retry = () => {
    if ((state.kind === "answered" || state.kind === "abstained") && state.recorded) {
      sendQuery(state.response.query)
      return
    }
    const request = lastRequest.current
    if (request) submit(request.query, request.filters, request.mode)
  }

  const onExample = (example: ExamplePrompt) => {
    actionSeq.current += 1
    const seq = actionSeq.current
    void getRecordedResponse(example.id).then((recordedResponse) => {
      if (!mountedRef.current || seq !== actionSeq.current) return
      if (recordedResponse) {
        setSelectedCitationId(null)
        showRecorded(recordedResponse, RECORDED_AT)
      } else {
        sendQuery(example.query)
      }
    })
  }

  const response =
    state.kind === "answered" || state.kind === "abstained" ? state.response : null
  const citations = response?.citations ?? []
  const selectedCitation =
    citations.find((citation) => citation.citation_id === selectedCitationId) ?? citations[0] ?? null

  return (
    <div className="min-h-screen bg-[#f3f6f4] text-[#183238]">
      <a className="skip-link" href="#contenido-principal">
        Saltar al contenido
      </a>
      <header className="border-b border-[#d5dfdc] bg-white" role="banner">
        <div className="mx-auto flex max-w-[90rem] items-center justify-between gap-5 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <div aria-hidden="true" className="brand-mark">
              F
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-[-0.035em]">FinRAG</h1>
              <p className="text-sm text-[#526561]">Asistente de cumplimiento normativo</p>
            </div>
          </div>
          <span className="hidden items-center gap-2 text-sm text-[#526561] sm:flex">
            <span aria-hidden="true" className="size-2 rounded-full bg-[#287267]" />
            Evidencia verificable
          </span>
        </div>
      </header>

      <section
        aria-label="Cifras clave"
        className="border-b border-[#d5dfdc] bg-[#edf3f0]"
      >
        <div className="mx-auto flex max-w-[90rem] flex-col items-start justify-between gap-3 px-5 py-3 sm:flex-row sm:items-center sm:px-8">
          <p className="text-sm leading-6 text-[#294441]">
            {[
              `${NORMA_OPTIONS.length} normas oficiales`,
              headlineMetrics.recallAt5 === null
                ? null
                : `Recall@5 ${formatMetric(headlineMetrics.recallAt5)}`,
              headlineMetrics.abstentionF1 === null
                ? null
                : `Abstention F1 ${formatMetric(headlineMetrics.abstentionF1)}`,
              "cada cita verificada contra el texto recuperado",
            ]
              .filter((item): item is string => item !== null)
              .join(" · ")}
          </p>
          <button
            className="min-h-10 shrink-0 rounded-md border border-[#91aaa2] bg-white px-3 py-2 text-sm font-semibold text-[#205d58] hover:bg-[#f7faf8]"
            onClick={() => selectTab("metricas")}
            type="button"
          >
            Ver métricas &amp; ablation
          </button>
        </div>
      </section>

      <div className="border-b border-[#d5dfdc] bg-white">
        <div
          aria-label="Vistas de FinRAG"
          className="mx-auto flex max-w-[90rem] gap-1 px-4 sm:px-8"
          role="tablist"
        >
          {TABS.map((item) => {
            const selected = tab === item.id
            return (
              <button
                aria-controls={`panel-${item.id}`}
                aria-selected={selected}
                className={`-mb-px border-b-2 px-3 py-3 text-sm font-medium transition-colors ${
                  selected
                    ? "border-[#287267] text-[#183238]"
                    : "border-transparent text-[#526561] hover:text-[#183238]"
                }`}
                id={`tab-${item.id}`}
                key={item.id}
                onClick={() => selectTab(item.id)}
                onKeyDown={(event) => onTabKeyDown(event, item.id)}
                ref={(element) => {
                  tabRefs.current[item.id] = element
                }}
                role="tab"
                tabIndex={selected ? 0 : -1}
                type="button"
              >
                {item.label}
              </button>
            )
          })}
        </div>
      </div>

      <main id="contenido-principal">
      <div
        aria-labelledby="tab-consulta"
        hidden={tab !== "consulta"}
        id="panel-consulta"
        role="tabpanel"
      >
      <div className="mx-auto grid max-w-[90rem] grid-cols-1 items-start gap-5 px-4 py-5 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1.08fr)_minmax(24rem,0.92fr)]">
        <section aria-labelledby="titulo-chat" className="panel min-w-0">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">Consulta jurídica</p>
              <h2 className="panel-title" id="titulo-chat">
                Chat normativo
              </h2>
            </div>
            <span className="panel-index">01</span>
          </div>
          <ChatPanel
            mode={mode}
            normas={normas}
            onModeChange={setMode}
            onNormasChange={setNormas}
            onQueryChange={setQuery}
            onExample={onExample}
            onRetry={retry}
            onSend={sendQuery}
            query={query}
            state={state}
            selectedCitationId={selectedCitation?.citation_id ?? null}
            onCitationSelect={setSelectedCitationId}
            retryAt={retryAt}
          />
        </section>

        <section aria-labelledby="titulo-inspector" className="panel min-w-0">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">Fuente y recuperación</p>
              <h2 className="panel-title" id="titulo-inspector" aria-live="polite">
                Inspector de Evidencia
                {selectedCitation && (
                  <span className="sr-only">. Cita seleccionada: {selectedCitation.label}</span>
                )}
              </h2>
            </div>
            <span className="panel-index">02</span>
          </div>
          <EvidenceInspector
            citation={selectedCitation}
            hideLatency={
              (state.kind === "answered" || state.kind === "abstained") && Boolean(state.recorded)
            }
            response={response}
            selectedChunkId={selectedCitation?.chunk_id ?? null}
          />
        </section>
      </div>
      </div>

      <div
        aria-labelledby="tab-metricas"
        hidden={tab !== "metricas"}
        id="panel-metricas"
        role="tabpanel"
      >
        <div className="mx-auto max-w-[90rem] px-4 py-5 sm:px-8 sm:py-8">
          <section aria-labelledby="titulo-metricas" className="panel min-w-0">
            <div className="panel-heading">
              <div>
                <p className="section-kicker">Evaluación reproducible</p>
                <h2 className="panel-title" id="titulo-metricas">
                  Métricas &amp; Ablation Study
                </h2>
              </div>
              <span className="panel-index">03</span>
            </div>
            {metricsVisited && <MetricsView fetchImpl={fetchImpl} />}
          </section>
        </div>
      </div>
      </main>

      <footer className="mx-auto max-w-[90rem] px-5 pb-6 text-xs text-[#526561] sm:px-8">
        Respuestas basadas exclusivamente en el corpus normativo indexado.
      </footer>
    </div>
  )
}

function formatMetric(value: number): string {
  return new Intl.NumberFormat("es-ES", {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  }).format(value)
}
