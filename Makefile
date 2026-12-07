.PHONY: install lint test check frontend-check ingest ingest-download ingest-parse qdrant-up qdrant-down ml-build app-build app-up space-build deploy-space index index-cloud index-variant test-models test-smoke ask eval ablation openapi

install:
	uv sync --all-groups
	npm --prefix frontend ci

lint:
	uv run ruff check . --extend-exclude .agents
	uv run ruff format --check . --extend-exclude .agents

test:
	uv run pytest

check: lint test frontend-check

# Fase 5: frontend (Vite + React + TS). Falla si los tipos OpenAPI derivan del snapshot.
frontend-check:
	npm --prefix frontend run check:api
	npm --prefix frontend run typecheck
	npm --prefix frontend run test
	npm --prefix frontend run build

# Ingesta del corpus (ver backend/README.md, sección "Ingesta del corpus").
ingest:
	uv run python -m finrag.ingest all

ingest-download:
	uv run python -m finrag.ingest download

ingest-parse:
	uv run python -m finrag.ingest parse

# Fase 2: Qdrant local (Docker) y contenedor de modelos `ml` (Linux CPU, D10).
qdrant-up:
	docker compose up -d qdrant

qdrant-down:
	docker compose down

ml-build:
	docker compose build ml

app-build:
	docker compose --profile app build app

app-up:
	docker compose --profile app up -d app

space-build:
	scripts/deploy_space.sh --build

deploy-space:
	scripts/deploy_space.sh $(SPACE)

index:
	docker compose run --rm ml uv run python -m finrag.retrieval index

index-cloud:
	docker compose run --rm --no-deps ml uv run python -m finrag.retrieval index

index-variant:
	docker compose run --rm ml uv run python -m finrag.retrieval index --scope-variant

test-models:
	docker compose run --rm ml uv run pytest -m "models and not corpus" -o addopts="-q --strict-markers"

test-smoke:
	docker compose run --rm ml uv run pytest backend/tests/retrieval/test_smoke_real.py -m "models and corpus" -o addopts="-q --strict-markers -s"

# Fase 3: consulta extremo a extremo en el contenedor ml (TAU=0.1212 calibrado en eval/config/tau.json para bge onnx-int8).
TAU ?= 0.1212
ask:
	docker compose run --rm ml uv run python -m finrag.generation ask "$(Q)" --tau $(TAU)

# Fase 4: evaluación y generación determinista de ABLATION.md.
eval:
	docker compose run --rm -e GIT_SHA=$$(git rev-parse --short HEAD) ml uv run python -m eval.run $(ARGS)

ablation:
	uv run python -m eval.ablation --manifest eval/config/ablation_manifest.yaml --out eval/reports/ABLATION.md

openapi:
	uv run python -m finrag.api.export_openapi
	npm --prefix frontend run gen:api
