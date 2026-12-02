"""Ámbito de actos delegados en el texto indexado y rerankeado (variante P1-10, T4.6)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import yaml

from finrag.contracts.legal import LegalChunk, Norma

DEFAULT_CATALOG_PATH = Path("docs/corpus/catalog.yaml")

DELEGATED_PARENT_REGULATIONS: dict[Norma, str] = {
    Norma.DORA_RTS_ICT_RISK: "Desarrolla el Reglamento (UE) 2022/2554 (DORA)",
    Norma.DORA_RTS_INCIDENTS: "Desarrolla el Reglamento (UE) 2022/2554 (DORA)",
    Norma.DORA_RTS_ICT_CONTRACTS: "Desarrolla el Reglamento (UE) 2022/2554 (DORA)",
    Norma.MICA_RTS_CASP_AUTH: "Desarrolla el Reglamento (UE) 2023/1114 (MiCA)",
}


def load_catalog_titles(catalog_path: Path = DEFAULT_CATALOG_PATH) -> dict[Norma, str]:
    """Lee los títulos oficiales de ``docs/corpus/catalog.yaml`` en tiempo de ejecución."""
    raw = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("documents"), list):
        raise ValueError(f"Catálogo inválido en {catalog_path}: falta la lista 'documents'")

    titles: dict[Norma, str] = {}
    for entry in raw["documents"]:
        if not isinstance(entry, dict):
            continue
        norma_raw = entry.get("norma")
        title_raw = entry.get("title")
        if norma_raw is None or title_raw is None:
            continue
        norma = Norma(str(norma_raw))
        title = str(title_raw).strip()
        if not title:
            raise ValueError(f"Título vacío para {norma.value} en {catalog_path}")
        titles[norma] = title
    return titles


def format_embedding_text(
    chunk: LegalChunk,
    *,
    scope_variant: bool = False,
    catalog_titles: Mapping[Norma, str] | None = None,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
) -> str:
    """Devuelve el texto para embeddings/reranker, opcionalmente con ámbito de acto delegado."""
    if not scope_variant or chunk.norma not in DELEGATED_PARENT_REGULATIONS:
        return chunk.embedding_text

    titles = load_catalog_titles(catalog_path) if catalog_titles is None else catalog_titles
    if chunk.norma not in titles:
        raise KeyError(f"Falta el título de '{chunk.norma.value}' en {catalog_path}")

    parent_reg = DELEGATED_PARENT_REGULATIONS[chunk.norma]
    scope_line = f"{titles[chunk.norma]} — {parent_reg}"
    return f"{scope_line}\n{chunk.embedding_text}"
