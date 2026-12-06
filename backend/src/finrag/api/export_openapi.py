"""Genera el snapshot versionado del esquema OpenAPI."""

from __future__ import annotations

import json
from pathlib import Path

from finrag.api.app import REPO_ROOT, create_app
from finrag.api.deps import ApiDeps
from finrag.contracts.api import HealthResponse


class _SnapshotHealthProbe:
    """Probe falsa para exportar el esquema sin cargar settings ni Qdrant."""

    def check(self) -> HealthResponse:
        return HealthResponse(
            status="degraded",
            version="0.0.1",
            qdrant_ok=False,
            collection_points=None,
            embedding_model="snapshot",
            reranker_model="snapshot",
            llm_primary="snapshot",
            llm_active_provider=None,
        )


def export_openapi(snapshot_path: Path | None = None) -> Path:
    """Escribe el esquema con la misma serialización que valida el test de contrato."""
    deps = ApiDeps(
        health=_SnapshotHealthProbe(),
        manifest_path=Path("manifest.yaml"),
        reports_dir=Path("reports"),
    )
    schema = create_app(deps).openapi()
    serialized = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    target = snapshot_path or REPO_ROOT / "docs/api/openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(serialized, encoding="utf-8")
    return target


def main() -> None:
    """Genera el snapshot OpenAPI del repositorio."""
    export_openapi()


if __name__ == "__main__":
    main()
