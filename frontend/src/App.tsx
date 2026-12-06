import { Button } from "@/components/ui/button"

/** Placeholder de T5.4: prueba que Tailwind y shadcn/ui funcionan. La maquetación real es de T5.6. */
export default function App() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="border-b px-6 py-4">
        <h1 className="text-lg font-semibold">FinRAG</h1>
      </header>
      <main className="grid flex-1 grid-cols-1 gap-4 p-6 md:grid-cols-2">
        <section aria-labelledby="titulo-chat" className="rounded-lg border p-4">
          <h2 id="titulo-chat" className="text-sm font-medium">
            Chat normativo
          </h2>
        </section>
        <section aria-labelledby="titulo-inspector" className="rounded-lg border p-4">
          <h2 id="titulo-inspector" className="text-sm font-medium">
            Inspector de Evidencia
          </h2>
        </section>
      </main>
      <footer className="px-6 pb-6">
        <Button disabled>Preguntar</Button>
      </footer>
    </div>
  )
}
