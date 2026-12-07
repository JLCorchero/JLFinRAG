import { useRef, useState } from "react"

import type { QueryRequest } from "@/api/types"
import { ChatPanel } from "@/components/ChatPanel"
import { EvidenceInspector } from "@/components/EvidenceInspector"
import { useFinRAGQuery } from "@/hooks/useFinRAGQuery"
import type { components } from "@/api/schema"

type Norma = components["schemas"]["Norma"]

type AppProps = {
  fetchImpl?: typeof fetch
}

export default function App({ fetchImpl }: AppProps) {
  const { state, submit } = useFinRAGQuery({ fetchImpl })
  const [query, setQuery] = useState("")
  const [normas, setNormas] = useState<Norma[]>([])
  const [mode, setMode] = useState<QueryRequest["mode"]>("hybrid_rerank")
  const [selectedCitationId, setSelectedCitationId] = useState<string | null>(null)
  const lastRequest = useRef<QueryRequest | null>(null)

  const sendQuery = (text: string) => {
    const request: QueryRequest = { query: text, filters: { normas }, mode }
    lastRequest.current = request
    setSelectedCitationId(null)
    submit(request.query, request.filters, request.mode)
  }

  const retry = () => {
    const request = lastRequest.current
    if (request) submit(request.query, request.filters, request.mode)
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

      <main
        className="mx-auto grid max-w-[90rem] grid-cols-1 items-start gap-5 px-4 py-5 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1.08fr)_minmax(24rem,0.92fr)]"
        id="contenido-principal"
      >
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
            onRetry={retry}
            onSend={sendQuery}
            query={query}
            state={state}
            selectedCitationId={selectedCitation?.citation_id ?? null}
            onCitationSelect={setSelectedCitationId}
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
            response={response}
            selectedChunkId={selectedCitation?.chunk_id ?? null}
          />
        </section>
      </main>
      <footer className="mx-auto max-w-[90rem] px-5 pb-6 text-xs text-[#526561] sm:px-8">
        Respuestas basadas exclusivamente en el corpus normativo indexado.
      </footer>
    </div>
  )
}
