#!/usr/bin/env bash
# Despliegue manual y reproducible del Space de Hugging Face (ADR-006, D9 del plan de la Fase 6).
#
# Ensambla en un directorio temporal el contexto que necesita docker/app.Dockerfile a partir de un
# commit (git archive: nunca entran ficheros sin versionar como .env), fija el repo y la revisión del
# ONNX INT8 calibrado (el build lo descarga y verifica su sha256) y añade el README.md del Space;
# después lo sube con `hf upload`.
#
# Uso:
#   scripts/deploy_space.sh --dry-run          # solo ensambla y lista el contexto
#   scripts/deploy_space.sh --build            # ensambla y construye la imagen en local (validación)
#   scripts/deploy_space.sh <usuario/space>    # ensambla y sube al Space (requiere HF_TOKEN)
#
# Opciones: --allow-dirty permite desplegar con cambios sin commitear (se despliega igualmente HEAD).
# Los secretos del Space (QDRANT_URL, QDRANT_API_KEY, clave del LLM) se configuran solo en
# Settings → Secrets del Space; este script nunca los lee ni los sube.
set -euo pipefail

ONNX_REPO="JLCorchero/bge-reranker-v2-m3-onnx-int8"
ONNX_REVISION="c92dcdeab75fffba9bbdb773ef3c30e658bd7e68"
ONNX_SHA256="00b83a14874007d49c92dab3c42ec9fffd7ffa11e0a1e822ba562485bee50159"
SECRET_PATTERN='sk-ant-|gsk_|AIza[0-9A-Za-z_-]{20}|sk-or-|hf_[A-Za-z0-9]{30,}'

mode="upload"
space_id=""
allow_dirty=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) mode="dry-run" ;;
        --build) mode="build" ;;
        --allow-dirty) allow_dirty=1 ;;
        -h | --help) sed -n '2,16p' "$0"; exit 0 ;;
        -*) echo "Opción desconocida: $arg" >&2; exit 2 ;;
        *) space_id="$arg" ;;
    esac
done

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

if [[ "$mode" == "upload" && -z "$space_id" ]]; then
    echo "Falta el Space de destino (usuario/nombre)." >&2
    exit 2
fi
if [[ -n "$(git status --porcelain)" && "$allow_dirty" -eq 0 ]]; then
    echo "Hay cambios sin commitear; se despliega un commit. Usa --allow-dirty para desplegar HEAD igualmente." >&2
    exit 1
fi

sha="$(git rev-parse --short HEAD)"
ctx="$(mktemp -d "${TMPDIR:-/tmp}/finrag-space.XXXXXX")"
trap 'rm -rf "$ctx"' EXIT

# Informes FINAL: la lista vive en el Dockerfile (una sola fuente de verdad).
reports=()
while IFS= read -r line; do
    reports+=("$line")
done < <(sed -nE 's#^COPY (eval/reports/[^ ]+\.json) eval/reports/$#\1#p' docker/app.Dockerfile)
if [[ "${#reports[@]}" -eq 0 ]]; then
    echo "No se encontraron informes FINAL en docker/app.Dockerfile." >&2
    exit 1
fi

git archive --format=tar HEAD \
    pyproject.toml uv.lock backend/src backend/README.md frontend \
    docs/corpus/catalog.yaml eval/config docker/app.Dockerfile "${reports[@]}" \
    | tar -x -C "$ctx"

# Dockerfile en la raíz, con los modelos horneados (arranque sin red a HF, HF_HUB_OFFLINE=1).
sed 's/^ARG BAKE_MODELS=0$/ARG BAKE_MODELS=1/' "$ctx/docker/app.Dockerfile" > "$ctx/Dockerfile"
rm "$ctx/docker/app.Dockerfile"
grep -q '^ARG BAKE_MODELS=1$' "$ctx/Dockerfile" || { echo "No se pudo fijar BAKE_MODELS=1." >&2; exit 1; }

# ONNX INT8 calibrado: el repo del Space admite 1 GB, así que el build lo descarga del repo de modelo
# público fijando la revisión; el Dockerfile verifica el sha256 con el que se calibró τ.
sed -i.bak -E \
    -e "s#^ARG ONNX_REPO=\"\"\$#ARG ONNX_REPO=$ONNX_REPO#" \
    -e "s#^ARG ONNX_REVISION=\"\"\$#ARG ONNX_REVISION=$ONNX_REVISION#" \
    "$ctx/Dockerfile"
rm "$ctx/Dockerfile.bak"
grep -q "^ARG ONNX_REVISION=$ONNX_REVISION\$" "$ctx/Dockerfile" || { echo "No se pudo fijar el repo del ONNX." >&2; exit 1; }
grep -q "^ARG ONNX_SHA256=$ONNX_SHA256\$" "$ctx/Dockerfile" || { echo "El sha256 del Dockerfile no es el calibrado." >&2; exit 1; }
mkdir -p "$ctx/docker/models/onnx"
touch "$ctx/docker/models/onnx/.gitkeep"

cat > "$ctx/.dockerignore" << 'EOF'
.git
**/__pycache__
frontend/node_modules
frontend/dist
.env
.env.*
EOF

cat > "$ctx/README.md" << 'EOF'
---
title: FinRAG
emoji: ⚖️
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 7860
startup_duration_timeout: 30m
pinned: false
short_description: RAG normativo bancario con citas verificables y abstención
---

# FinRAG — demo

Asistente de cumplimiento normativo (Reglamento de IA, DORA, MiCA y circulares del Banco de España) con
búsqueda híbrida, reranker, citas verificadas y abstención en doble capa. Demo con límite de consultas
por IP y tope diario. El código, la evaluación y la ejecución local a 0 € están en el repositorio del proyecto.
EOF

# Barreras de seguridad: ningún .env ni nada con forma de clave en el contexto.
if find "$ctx" -name '.env*' -not -name '.env.example' | grep -q .; then
    echo "El contexto contiene un fichero .env; se aborta." >&2
    exit 1
fi
if grep -rIlE "$SECRET_PATTERN" "$ctx" > /dev/null; then
    echo "El contexto contiene algo con forma de clave; se aborta." >&2
    exit 1
fi

echo "Contexto del Space ensamblado desde $sha ($(du -sh "$ctx" | cut -f1))."

case "$mode" in
    dry-run)
        (cd "$ctx" && find . -type f -not -path './frontend/*' -not -path './backend/src/*' | sort)
        echo "frontend/: $(find "$ctx/frontend" -type f | wc -l | tr -d ' ') ficheros; backend/src/: $(find "$ctx/backend/src" -type f | wc -l | tr -d ' ') ficheros"
        ;;
    build)
        docker build --load -t finrag-space:"$sha" "$ctx"
        echo "Imagen finrag-space:$sha construida."
        ;;
    upload)
        # Solo se lee la línea HF_TOKEN de .env, sin ejecutarlo ni exportar el resto de secretos.
        if [[ -z "${HF_TOKEN:-}" && -f .env ]]; then
            HF_TOKEN="$(sed -nE 's/^HF_TOKEN=["'\'']?([^"'\''#[:space:]]+).*$/\1/p' .env | tail -n 1)"
            export HF_TOKEN
        fi
        if [[ -z "${HF_TOKEN:-}" ]]; then
            echo "Falta HF_TOKEN (en el entorno o en .env)." >&2
            exit 1
        fi
        uv run hf upload "$space_id" "$ctx" . --repo-type space --delete '*' \
            --commit-message "deploy: FinRAG $sha"
        echo "Subido a $space_id desde $sha. El Space reconstruye la imagen; sigue el log en su pestaña Logs."
        ;;
esac
