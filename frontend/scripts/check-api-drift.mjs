// Comprueba que src/api/schema.d.ts coincide con el snapshot de la API (docs/api/openapi.json).
// Node puro, sin dependencias extra: regenera los tipos en un fichero temporal y los compara.
import { execFileSync } from "node:child_process"
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

const frontendDir = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const snapshot = resolve(frontendDir, "../docs/api/openapi.json")
const committed = resolve(frontendDir, "src/api/schema.d.ts")
const cli = resolve(frontendDir, "node_modules/openapi-typescript/bin/cli.js")

if (!existsSync(committed)) {
  console.error(`Falta ${committed}. Ejecuta "make openapi" para generarlo.`)
  process.exit(1)
}

const workDir = mkdtempSync(join(tmpdir(), "finrag-schema-"))
try {
  const generated = join(workDir, "schema.d.ts")
  execFileSync(process.execPath, [cli, snapshot, "-o", generated], { stdio: "pipe" })

  if (readFileSync(generated, "utf8") !== readFileSync(committed, "utf8")) {
    console.error(
      [
        "Deriva de tipos: frontend/src/api/schema.d.ts no coincide con docs/api/openapi.json.",
        'Ejecuta "make openapi" para regenerar los tipos y revisa el diff antes de commitear.',
      ].join("\n"),
    )
    process.exit(1)
  }
  console.log("Tipos OpenAPI al día: schema.d.ts coincide con docs/api/openapi.json.")
} finally {
  rmSync(workDir, { recursive: true, force: true })
}
