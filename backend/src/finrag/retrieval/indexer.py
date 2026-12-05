"""Indexador de Qdrant: colecciones versionadas, alias atómico y rollback (T2.4)."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict
from qdrant_client import QdrantClient, models

from finrag.contracts.legal import LegalChunk, UnitType
from finrag.retrieval.embedder import EmbeddedText, Embedder
from finrag.retrieval.embedding_cache import (
    corpus_embedding_key,
    load_embeddings,
    load_text_embeddings,
    save_embeddings,
    save_text_embeddings,
    subset_tag,
    text_cache_key,
    text_hash,
)
from finrag.retrieval.scope import DEFAULT_CATALOG_PATH, format_embedding_text, load_catalog_titles

_UPSERT_BATCH = 64
logger = logging.getLogger(__name__)
_COLLECTION_PREFIX = "finrag_chunks_"
# Nombre de colección: finrag_chunks_{sha12}_{slug}_{subset}_{YYYYMMDDTHHMMSSffffffZ}.
# El slug (última parte del modelo, minúsculas) admite dígitos, puntos y guiones,
# nunca guiones bajos; subset son 6 caracteres hexadecimales.
_COLLECTION_NAME_RE = re.compile(
    rf"^{re.escape(_COLLECTION_PREFIX)}(?P<sha>[0-9a-f]{{12}})_"
    rf"(?P<slug>[a-z0-9.-]+)_(?P<subset>[0-9a-f]{{6}})"
    r"(?P<variant>_scope)?_"
    r"(?P<ts>\d{8}T\d{12}Z)$"
)
_PAYLOAD_INDEX_FIELDS = ("norma", "doc_id", "article_id", "unit_type", "articulo")


class IndexReport(BaseModel):
    """Resultado de una indexación (o reutilización) de la colección."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    collection: str
    alias: str
    chunks_sha256: str
    points: int
    excluded_chunks: int
    reused: bool
    embedded_from_cache: bool
    elapsed_s: float


def load_indexable_chunks(
    path: Path,
    exclude_unit_types: frozenset[UnitType] = frozenset({UnitType.CONSIDERANDO}),
) -> tuple[list[LegalChunk], int]:
    """Lee ``chunks.jsonl`` y devuelve los chunks incluidos y el número de excluidos.

    Cada línea se valida con ``LegalChunk.model_validate``. Los chunks cuyo
    ``unit_type`` está en ``exclude_unit_types`` se descartan (por defecto, los
    considerandos, ADR-001).
    """
    chunks: list[LegalChunk] = []
    excluidos = 0
    with path.open("r", encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            chunk = LegalChunk.model_validate(json.loads(linea))
            if chunk.unit_type in exclude_unit_types:
                excluidos += 1
            else:
                chunks.append(chunk)
    return chunks, excluidos


def collection_prefix(
    chunks_sha256: str,
    embedding_model: str,
    subset: str,
    *,
    scope_variant: bool = False,
) -> str:
    """Prefijo de colección: ``finrag_chunks_{sha12}_{slug}_{subset}[_scope]``."""
    raw_slug = embedding_model.rstrip("/").split("/")[-1].lower()
    slug = re.sub(r"[^a-z0-9.-]+", "-", raw_slug).strip("-")
    if not slug:
        raise ValueError(f"el nombre del modelo '{embedding_model}' no produce un slug válido")
    suffix = "_scope" if scope_variant else ""
    return f"{_COLLECTION_PREFIX}{chunks_sha256[:12]}_{slug}_{subset}{suffix}"


def is_scope_variant_collection(name: str) -> bool:
    """Indica si el nombre de colección corresponde a la variante de ámbito (P1-10)."""
    match = _COLLECTION_NAME_RE.match(name)
    if match is not None:
        return match.group("variant") == "_scope"
    return "_scope_" in name


def new_collection_name(prefix: str, now: datetime) -> str:
    """Nombre de colección con sufijo temporal UTC y microsegundos (reloj inyectable)."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)
    return f"{prefix}_{now:%Y%m%dT%H%M%S%fZ}"


def point_id(chunk_id: str) -> str:
    """Identificador determinista de punto: ``str(uuid5(NAMESPACE_URL, chunk_id))``."""
    return str(uuid5(NAMESPACE_URL, chunk_id))


def _alias_collection(client: QdrantClient, alias: str) -> str | None:
    """Nombre de la colección a la que apunta ``alias``, o ``None`` si no existe."""
    for descripcion in client.get_aliases().aliases:
        if descripcion.alias_name == alias:
            return descripcion.collection_name
    return None


def parse_collection_name(name: str) -> tuple[str, str, str, str] | None:
    """Parsea ``finrag_chunks_{sha12}_{slug}_{subset}_{ts}`` en ``(sha12, slug, subset, ts)``.

    Devuelve ``None`` si el nombre no encaja con el formato de colección versionada.
    """
    match = _COLLECTION_NAME_RE.match(name)
    if match is None:
        return None
    return (
        match.group("sha"),
        match.group("slug"),
        match.group("subset"),
        match.group("ts"),
    )


def _collection_prefix_of(name: str) -> str | None:
    """Prefijo completo (sha + slug + subset, sin sufijo temporal) o ``None``."""
    parsed = parse_collection_name(name)
    if parsed is None:
        return None
    sha, slug, subset, _ = parsed
    return f"{_COLLECTION_PREFIX}{sha}_{slug}_{subset}"


def _family_of(name: str) -> tuple[str, str] | None:
    """Familia ``(slug, subset)`` de una colección versionada, o ``None``."""
    parsed = parse_collection_name(name)
    if parsed is None:
        return None
    _, slug, subset, _ = parsed
    return (slug, subset)


def _inactive_family_sorted(
    client: QdrantClient,
    family: tuple[str, str],
    activa: str | None,
    *,
    before_ts: str | None = None,
) -> list[str]:
    """Colecciones inactivas de esa familia, de la más reciente a la más antigua.

    El orden se hace por el sufijo temporal (``YYYYMMDDTHHMMSSffffffZ``), que es
    lexicográficamente equivalente al orden cronológico, con independencia del sha.
    Si ``before_ts`` se indica, solo incluye colecciones estrictamente anteriores.
    """
    candidatas: list[tuple[str, str]] = []
    for descripcion in client.get_collections().collections:
        nombre = descripcion.name
        if nombre == activa:
            continue
        parsed = parse_collection_name(nombre)
        if parsed is None:
            continue
        if (parsed[1], parsed[2]) != family:
            continue
        if before_ts is not None and parsed[3] >= before_ts:
            continue
        candidatas.append((parsed[3], nombre))
    return [nombre for _, nombre in sorted(candidatas, reverse=True)]


def _resolve_scope_variant_embeddings(
    chunks: list[LegalChunk],
    textos: list[str],
    embedder: Embedder,
    *,
    base_cache_path: Path,
    cache_dir: Path,
) -> tuple[list[EmbeddedText], bool]:
    """Reutiliza embeddings por hash de texto y solo calcula los textos modificados."""
    by_hash: dict[str, EmbeddedText] = {}

    chunk_ids = [c.chunk_id for c in chunks]
    try:
        base_embs = load_embeddings(base_cache_path, chunk_ids)
        for chunk, emb in zip(chunks, base_embs, strict=True):
            by_hash[text_hash(chunk.embedding_text)] = emb
    except FileNotFoundError:
        pass
    except ValueError as exc:
        logger.warning("Caché base inválida (%s): %s; se ignora", base_cache_path, exc)

    t_key = text_cache_key(embedder.model_name, embedder.precision, embedder.doc_max_length)
    text_cache_path = cache_dir / f"{t_key}.npz"
    try:
        by_hash.update(load_text_embeddings(text_cache_path))
    except FileNotFoundError:
        pass
    except ValueError as exc:
        logger.warning("Caché por texto inválida (%s): %s; se recalculará", text_cache_path, exc)

    missing_hashes: list[str] = []
    missing_texts: list[str] = []
    seen_missing: set[str] = set()
    for texto in textos:
        h = text_hash(texto)
        if h not in by_hash and h not in seen_missing:
            seen_missing.add(h)
            missing_hashes.append(h)
            missing_texts.append(texto)

    if missing_texts:
        new_embs = embedder.encode_documents(missing_texts)
        if len(new_embs) != len(missing_texts):
            raise ValueError("el embedder devolvió un número de vectores distinto al de textos")
        for h, emb in zip(missing_hashes, new_embs, strict=True):
            by_hash[h] = emb
        save_text_embeddings(text_cache_path, by_hash)

    logger.info(
        "Variante P1-10: %d textos totales, %d recalculados, %d reutilizados de caché",
        len(textos),
        len(missing_texts),
        len(textos) - len(missing_texts),
    )
    resolved = [by_hash[text_hash(t)] for t in textos]
    return resolved, len(missing_texts) == 0


def build_index(
    client: QdrantClient,
    chunks_path: Path,
    embedder: Embedder,
    *,
    alias: str,
    cache_dir: Path,
    force: bool = False,
    keep_previous: int = 1,
    now: datetime | None = None,
    exclude_unit_types: frozenset[UnitType] = frozenset({UnitType.CONSIDERANDO}),
    scope_variant: bool = False,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
) -> IndexReport:
    """Construye (o reutiliza) la colección versionada y mueve el alias atómicamente.

    Sigue los pasos 1-7 del plan: nunca escribe en una colección existente, solo
    mueve el alias tras comprobar el conteo, usa una única llamada
    ``update_collection_aliases`` y poda las colecciones antiguas.
    Si ``scope_variant=True``, indexa en una colección nueva ``..._scope_...`` sin
    mover el alias y reutilizando embeddings por texto.
    """
    inicio = time.perf_counter()
    if keep_previous < 0:
        raise ValueError("keep_previous debe ser >= 0")
    if now is None:
        now = datetime.now(UTC)

    chunks, excluidos = load_indexable_chunks(chunks_path, exclude_unit_types)
    if not chunks:  # paso 1
        raise ValueError("no hay chunks indexables en el fichero")

    contenido = chunks_path.read_bytes()  # paso 2: sha256 del fichero completo
    chunks_sha256 = hashlib.sha256(contenido).hexdigest()
    subset = subset_tag(exclude_unit_types)
    prefix = collection_prefix(
        chunks_sha256, embedder.model_name, subset, scope_variant=scope_variant
    )

    # paso 3: reutilización (sin force) si el alias ya apunta a una colección de este prefijo.
    activa = _alias_collection(client, alias)
    if (
        not scope_variant
        and not force
        and activa is not None
        and _collection_prefix_of(activa) == prefix
    ):
        conteo = client.count(activa, exact=True).count
        if conteo == len(chunks):
            return IndexReport(
                collection=activa,
                alias=alias,
                chunks_sha256=chunks_sha256,
                points=len(chunks),
                excluded_chunks=excluidos,
                reused=True,
                embedded_from_cache=False,
                elapsed_s=time.perf_counter() - inicio,
            )

    # paso 4: embeddings desde la caché o re-calculados y guardados.
    chunk_ids = [c.chunk_id for c in chunks]
    clave = corpus_embedding_key(
        chunks_sha256,
        embedder.model_name,
        embedder.precision,
        embedder.doc_max_length,
        subset,
    )
    cache_path = cache_dir / f"{clave}.npz"
    embedded_from_cache = False
    if scope_variant:
        catalog_titles = load_catalog_titles(catalog_path)
        textos = [
            format_embedding_text(c, scope_variant=True, catalog_titles=catalog_titles)
            for c in chunks
        ]
        embeddings, embedded_from_cache = _resolve_scope_variant_embeddings(
            chunks,
            textos,
            embedder,
            base_cache_path=cache_path,
            cache_dir=cache_dir,
        )
    else:
        try:
            embeddings = load_embeddings(cache_path, chunk_ids)
            embedded_from_cache = True
        except FileNotFoundError:
            embeddings = None
        except ValueError as exc:
            logger.warning("Caché de embeddings inválida (%s): %s; se recalculará", cache_path, exc)
            embeddings = None

        if embeddings is None:
            textos = [c.embedding_text for c in chunks]
            embeddings = embedder.encode_documents(textos)
            if len(embeddings) == len(chunks):
                save_embeddings(cache_path, chunk_ids, embeddings)

    if len(embeddings) != len(chunks):
        raise ValueError("el embedder devolvió un número de vectores distinto al de chunks")

    # Crea SIEMPRE una colección nueva.
    collection = new_collection_name(prefix, now)
    if client.collection_exists(collection):
        raise RuntimeError(f"la colección '{collection}' ya existe")
    client.create_collection(
        collection,
        vectors_config={
            "dense": models.VectorParams(size=embedder.dim, distance=models.Distance.COSINE)
        },
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
    )
    try:
        for campo in _PAYLOAD_INDEX_FIELDS:
            client.create_payload_index(
                collection, campo, field_schema=models.PayloadSchemaType.KEYWORD, wait=True
            )

        puntos: list[models.PointStruct] = []
        for chunk, emb in zip(chunks, embeddings, strict=True):
            puntos.append(
                models.PointStruct(
                    id=point_id(chunk.chunk_id),
                    vector={
                        "dense": list(emb.dense),
                        "sparse": models.SparseVector(
                            indices=list(emb.sparse_indices), values=list(emb.sparse_values)
                        ),
                    },
                    payload=chunk.model_dump(mode="json"),
                )
            )
        for i in range(0, len(puntos), _UPSERT_BATCH):
            client.upsert(collection, puntos[i : i + _UPSERT_BATCH], wait=True)

        # paso 5: verifica el conteo antes de tocar el alias.
        if client.count(collection, exact=True).count != len(chunks):
            raise RuntimeError(
                "el conteo de la colección nueva no coincide con el número de chunks"
            )
    except BaseException:
        # Si falla carga/conteo, intenta borrar la colección sin ocultar el error original.
        try:
            client.delete_collection(collection)
        except Exception as cleanup_exc:
            logger.warning(
                "No se pudo borrar la colección huérfana '%s' tras fallo de carga: %s",
                collection,
                cleanup_exc,
            )
        raise

    if not scope_variant:
        # paso 6: cambio de alias en una sola llamada atómica.
        if activa is not None:
            operaciones: list[models.AliasOperations] = [
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias)),
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(collection_name=collection, alias_name=alias)
                ),
            ]
        else:
            operaciones = [
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(collection_name=collection, alias_name=alias)
                )
            ]
        try:
            client.update_collection_aliases(operaciones)
        except BaseException:
            # Si el alias ya apunta a la colección nueva (p. ej. timeout), no borrarla.
            try:
                actual = _alias_collection(client, alias)
            except Exception as check_exc:
                logger.warning(
                    "No se pudo comprobar el alias '%s' tras fallo de conmutación; "
                    "se conserva '%s': %s",
                    alias,
                    collection,
                    check_exc,
                )
                raise
            if actual != collection:
                try:
                    client.delete_collection(collection)
                except Exception as cleanup_exc:
                    logger.warning(
                        "No se pudo borrar la colección huérfana '%s' tras fallo de alias: %s",
                        collection,
                        cleanup_exc,
                    )
            raise

        # paso 7: poda de la misma familia (slug + subset), independientemente del sha.
        familia = _family_of(collection)
        if familia is None:
            raise RuntimeError(f"la colección recién creada '{collection}' no es versionada")
        for nombre in _inactive_family_sorted(client, familia, collection)[keep_previous:]:
            client.delete_collection(nombre)

    return IndexReport(
        collection=collection,
        alias=alias,
        chunks_sha256=chunks_sha256,
        points=len(chunks),
        excluded_chunks=excluidos,
        reused=False,
        embedded_from_cache=embedded_from_cache,
        elapsed_s=time.perf_counter() - inicio,
    )


def rollback(client: QdrantClient, *, alias: str) -> str:
    """Conmuta el alias a la colección inactiva más reciente de la misma familia.

    Una "familia" es ``(slug, subset)`` (mismo modelo y subconjunto de ``unit_type``),
    con independencia del sha del corpus, para poder volver a una versión anterior
    del corpus tras reingestar. Si no hay candidatas, lanza ``RuntimeError``.
    """
    activa = _alias_collection(client, alias)
    if activa is None:
        raise RuntimeError(f"el alias '{alias}' no apunta a ninguna colección")
    parsed = parse_collection_name(activa)
    if parsed is None:
        raise RuntimeError(f"la colección activa '{activa}' no es versionada")
    _, slug, subset, active_ts = parsed
    familia = (slug, subset)

    candidatas = _inactive_family_sorted(client, familia, activa, before_ts=active_ts)
    if not candidatas:
        raise RuntimeError("no hay colección anterior a la que volver")

    destino = candidatas[0]
    client.update_collection_aliases(
        [
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias)),
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(collection_name=destino, alias_name=alias)
            ),
        ]
    )
    return destino
