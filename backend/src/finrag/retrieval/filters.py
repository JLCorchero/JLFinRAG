"""Construcción de filtros Qdrant a partir de los filtros de consulta del contrato."""

from __future__ import annotations

from qdrant_client import models

from finrag.contracts.retrieval import QueryFilters


def build_qdrant_filter(filters: QueryFilters) -> models.Filter | None:
    """Traduce ``QueryFilters`` a un ``models.Filter`` de Qdrant, o ``None`` si no hay filtros.

    - ``normas`` → ``MatchAny`` sobre el campo ``norma``.
    - ``articulo`` → ``MatchValue`` sobre el campo ``articulo`` (ya normalizado).

    Los anexos y disposiciones tienen ``articulo=None`` en el payload, así que el
    filtro por artículo solo devuelve unidades de tipo ``articulo``/``norma``.
    """
    condiciones: list[models.FieldCondition] = []

    if filters.normas:
        condiciones.append(
            models.FieldCondition(
                key="norma",
                match=models.MatchAny(any=[norma.value for norma in filters.normas]),
            )
        )

    if filters.articulo is not None:
        condiciones.append(
            models.FieldCondition(
                key="articulo",
                match=models.MatchValue(value=filters.articulo),
            )
        )

    if not condiciones:
        return None
    return models.Filter(must=condiciones)
