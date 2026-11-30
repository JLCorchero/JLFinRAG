.PHONY: install lint test check ingest ingest-download ingest-parse

install:
	uv sync --all-groups

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

check: lint test

# Ingesta del corpus (ver backend/README.md, sección "Ingesta del corpus").
ingest:
	uv run python -m finrag.ingest all

ingest-download:
	uv run python -m finrag.ingest download

ingest-parse:
	uv run python -m finrag.ingest parse
