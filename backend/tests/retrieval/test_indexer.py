"""Tests del indexador (colecciones versionadas, alias atómico y rollback) — T2.4."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
from qdrant_client import QdrantClient

from finrag.contracts.legal import UnitType
from finrag.retrieval.embedder import EmbeddedText
from finrag.retrieval.indexer import (
    build_index,
    collection_prefix,
    load_indexable_chunks,
    new_collection_name,
    parse_collection_name,
    point_id,
    rollback,
)
from tests.contracts.factories import make_chunk
from tests.retrieval.fakes import FakeEmbedder

ALIAS = "finrag_chunks"
_T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def _minichunks() -> list:
    """6 chunks ``articulo`` + 1 ``considerando``."""
    return [
        make_chunk(unit_id="art-19", articulo="19", apartado="4"),
        make_chunk(unit_id="art-20", articulo="20", apartado=None),
        make_chunk(unit_id="art-30", articulo="30", apartado=None),
        make_chunk(unit_id="art-31", articulo="31", apartado=None),
        make_chunk(unit_id="art-40", articulo="40", apartado=None),
        make_chunk(unit_id="art-50", articulo="50", apartado=None),
        make_chunk(
            unit_id="cons-1",
            unit_type=UnitType.CONSIDERANDO,
            articulo=None,
            apartado=None,
            sub_chunk_index=0,
        ),
    ]


def _escribir_chunks(path: Path, chunks: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False) + "\n")


def _alias_a(client: QdrantClient, alias: str) -> str | None:
    for d in client.get_aliases().aliases:
        if d.alias_name == alias:
            return d.collection_name
    return None


class _SpyEmbedder(FakeEmbedder):
    """Cuenta las llamadas a ``encode_documents`` (para verificar la reutilización)."""

    def __init__(self, dim: int = 16) -> None:
        super().__init__(dim=dim)
        self.llamadas = 0

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]:
        self.llamadas += 1
        return super().encode_documents(texts)


class _DropEmbedder(FakeEmbedder):
    """Omite el último vector (provoca un conteo erróneo)."""

    model_name = "drop-embedder"  # clave de caché distinta: fuerza a re-embeder

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]:
        return super().encode_documents(texts[:-1])


@pytest.fixture()
def chunks_path(tmp_path: Path) -> Path:
    ruta = tmp_path / "chunks.jsonl"
    _escribir_chunks(ruta, _minichunks())
    return ruta


def test_load_indexable_chunks_excluye_considerando(chunks_path: Path) -> None:
    """Devuelve 6 chunks y excluye 1 considerando."""
    chunks, excluidos = load_indexable_chunks(chunks_path)
    assert len(chunks) == 6
    assert excluidos == 1
    assert all(c.unit_type != UnitType.CONSIDERANDO for c in chunks)


def test_load_indexable_chunks_sin_exclusiones(chunks_path: Path) -> None:
    """Sin exclusiones devuelve los 7 chunks."""
    chunks, excluidos = load_indexable_chunks(chunks_path, frozenset())
    assert len(chunks) == 7
    assert excluidos == 0


def test_collection_prefix_y_slug() -> None:
    """El prefijo usa el sha12, el slug del modelo en minúsculas y el subset."""
    prefijo = collection_prefix("a" * 64, "BAAI/bge-m3", "d1e2f3")
    assert prefijo == f"finrag_chunks_{'a' * 12}_bge-m3_d1e2f3"


def test_new_collection_name_utc_microsegundos() -> None:
    """El sufijo temporal es UTC con microsegundos y formato ``Z``."""
    nombre = new_collection_name("finrag_chunks_p", _T0)
    assert nombre == "finrag_chunks_p_20260101T000000000000Z"


def test_point_id_determinista() -> None:
    """``point_id`` es ``str(uuid5(NAMESPACE_URL, chunk_id))``."""
    assert point_id("32022R2554:art-19:0") == str(uuid5(NAMESPACE_URL, "32022R2554:art-19:0"))


def test_primera_ejecucion_crea_alias(chunks_path: Path, tmp_path: Path) -> None:
    """Primera indexación sin alias previo: crea la colección y el alias."""
    client = QdrantClient(":memory:")
    reporte = build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=tmp_path / "cache",
        now=_T0,
    )

    assert reporte.reused is False
    assert reporte.points == 6
    assert reporte.excluded_chunks == 1
    assert _alias_a(client, ALIAS) == reporte.collection
    assert client.count(reporte.collection, exact=True).count == 6


def test_segunda_ejecucion_reutiliza_sin_llamar_al_embedder(
    chunks_path: Path, tmp_path: Path
) -> None:
    """Segunda ejecución sin ``force``: ``reused=True`` y el embedder no se llama."""
    client = QdrantClient(":memory:")
    spy = _SpyEmbedder(dim=8)
    cache_dir = tmp_path / "cache"

    build_index(client, chunks_path, spy, alias=ALIAS, cache_dir=cache_dir, now=_T0)
    assert spy.llamadas == 1

    segundo = build_index(client, chunks_path, spy, alias=ALIAS, cache_dir=cache_dir, now=_T0)
    assert segundo.reused is True
    assert spy.llamadas == 1  # no volvió a embeder


def test_force_crea_coleccion_nueva_y_mueve_alias(chunks_path: Path, tmp_path: Path) -> None:
    """``force=True`` con el mismo fichero crea una colección nueva y mueve el alias."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    primero = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )
    segundo = build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    assert segundo.reused is False
    assert segundo.collection != primero.collection
    assert _alias_a(client, ALIAS) == segundo.collection


def test_cambiar_fichero_crea_coleccion_nueva(chunks_path: Path, tmp_path: Path) -> None:
    """Un fichero distinto (distinto sha) crea una colección nueva."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    primero = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )

    otro = tmp_path / "chunks2.jsonl"
    _escribir_chunks(otro, _minichunks()[:3])  # 3 chunks válidos (sin considerando)
    segundo = build_index(
        client,
        otro,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    assert segundo.reused is False
    assert segundo.collection != primero.collection
    assert _alias_a(client, ALIAS) == segundo.collection
    assert client.count(segundo.collection, exact=True).count == 3


def test_keep_previous_poda_colecciones(chunks_path: Path, tmp_path: Path) -> None:
    """Con ``keep_previous=1`` y tres indexaciones quedan 2 colecciones."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    embedder = FakeEmbedder(dim=8)

    for i, force in enumerate([False, True, True]):
        build_index(
            client,
            chunks_path,
            embedder,
            alias=ALIAS,
            cache_dir=cache_dir,
            force=force,
            now=datetime(2026, 1, 1, 0, 0, i, tzinfo=UTC),
        )

    colecciones = [c.name for c in client.get_collections().collections]
    activa = _alias_a(client, ALIAS)
    assert activa is not None
    assert len(colecciones) == 2
    assert activa in colecciones


def test_conteo_erroneo_alias_intacto_y_sin_huerfana(chunks_path: Path, tmp_path: Path) -> None:
    """Un embedder que omite un vector → excepción, alias intacto y sin huérfana."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    bueno = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )
    colecciones_antes = {c.name for c in client.get_collections().collections}

    with pytest.raises(ValueError, match="número de vectores"):
        build_index(
            client,
            chunks_path,
            _DropEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=cache_dir,
            force=True,
            now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        )

    assert _alias_a(client, ALIAS) == bueno.collection
    assert {c.name for c in client.get_collections().collections} == colecciones_antes


def test_cero_chunks_lanza_value_error(tmp_path: Path) -> None:
    """Un fichero sin chunks indexables → ``ValueError`` sin tocar Qdrant."""
    vacio = tmp_path / "vacio.jsonl"
    _escribir_chunks(vacio, [_minichunks()[-1]])  # solo el considerando

    client = QdrantClient(":memory:")
    with pytest.raises(ValueError, match="no hay chunks indexables"):
        build_index(
            client, vacio, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=tmp_path / "c", now=_T0
        )
    assert client.get_collections().collections == []


def test_rollback_vuelve_a_la_anterior(chunks_path: Path, tmp_path: Path) -> None:
    """``rollback`` conmuta el alias a la colección inactiva más reciente."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    primero = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )
    build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    destino = rollback(client, alias=ALIAS)
    assert destino == primero.collection
    assert _alias_a(client, ALIAS) == primero.collection


def test_rollback_sin_anterior_lanza_runtime_error(chunks_path: Path, tmp_path: Path) -> None:
    """Sin colección anterior, ``rollback`` lanza ``RuntimeError``."""
    client = QdrantClient(":memory:")
    build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=tmp_path / "c", now=_T0
    )

    with pytest.raises(RuntimeError, match="no hay colección anterior"):
        rollback(client, alias=ALIAS)


def test_rollback_cambia_de_sha(chunks_path: Path, tmp_path: Path) -> None:
    """``rollback`` vuelve a la versión anterior del corpus aunque cambie el sha."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    a = chunks_path
    b = tmp_path / "b.jsonl"
    _escribir_chunks(b, _minichunks()[:4])  # contenido distinto → sha distinto

    coleccion_a = build_index(
        client, a, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    ).collection
    coleccion_b = build_index(
        client,
        b,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    ).collection

    assert coleccion_a != coleccion_b
    destino = rollback(client, alias=ALIAS)
    assert destino == coleccion_a
    assert _alias_a(client, ALIAS) == coleccion_a


def test_keep_previous_poda_entre_shas_distintos(chunks_path: Path, tmp_path: Path) -> None:
    """Con ``keep_previous=1``, indexar A, B y C (3 shas) deja C (activa) y B; A se borra."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    embedder = FakeEmbedder(dim=8)

    a = chunks_path
    b = tmp_path / "b.jsonl"
    c = tmp_path / "c.jsonl"
    _escribir_chunks(b, _minichunks()[:4])
    _escribir_chunks(c, _minichunks()[:5])

    coleccion_a = build_index(
        client, a, embedder, alias=ALIAS, cache_dir=cache_dir, now=_T0
    ).collection
    coleccion_b = build_index(
        client,
        b,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    ).collection
    coleccion_c = build_index(
        client,
        c,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        now=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
    ).collection

    colecciones = {x.name for x in client.get_collections().collections}
    assert coleccion_a not in colecciones  # podada
    assert coleccion_b in colecciones
    assert coleccion_c in colecciones
    assert _alias_a(client, ALIAS) == coleccion_c


def test_otra_familia_no_se_poda_ni_se_elige_en_rollback(chunks_path: Path, tmp_path: Path) -> None:
    """Una colección de otra familia (otro subset) no se poda ni se elige en el rollback."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    # Familia por defecto (excluye considerandos).
    familia_defecto = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    ).collection
    # Otra familia: subset distinto (sin excluir considerandos).
    otra_familia = build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias="otro_alias",
        cache_dir=cache_dir,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        exclude_unit_types=frozenset(),
    ).collection

    # Forzar dos nuevas colecciones de la familia por defecto: la primera se poda,
    # pero la de otra familia sigue intacta.
    segunda_defecto = build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
    ).collection
    build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 3, tzinfo=UTC),
    )
    assert client.collection_exists(otra_familia)
    assert not client.collection_exists(familia_defecto)
    assert client.collection_exists(segunda_defecto)

    # El rollback de la familia por defecto no elige la colección de otra familia.
    destino = rollback(client, alias=ALIAS)
    assert destino == segunda_defecto
    assert destino != otra_familia


@pytest.mark.parametrize(
    ("nombre", "slug_esperado"),
    [
        ("finrag_chunks_0123456789ab_bge-m3_d1e2f3_20260101T000000000000Z", "bge-m3"),
        (
            "finrag_chunks_abcdef012345_qwen3-embedding-0.6b_a1b2c3_20261231T235959999999Z",
            "qwen3-embedding-0.6b",
        ),
    ],
)
def test_parse_collection_name_valido(nombre: str, slug_esperado: str) -> None:
    """Parsea correctamente nombres válidos en ``(sha12, slug, subset, ts)``."""
    parsed = parse_collection_name(nombre)
    assert parsed is not None
    sha, slug, subset, ts = parsed
    assert len(sha) == 12
    assert slug == slug_esperado
    assert len(subset) == 6
    assert len(ts) == 22


@pytest.mark.parametrize(
    "nombre",
    [
        "otra_coleccion",
        "finrag_chunks_zzzzzzzzzzzz_bge-m3_d1e2f3_20260101T000000000000Z",  # sha no hex
        "finrag_chunks_0123456789ab_bge_m3_d1e2f3_20260101T000000000000Z",  # slug con guion bajo
        "finrag_chunks_0123456789ab_bge-m3_d1e2f_20260101T000000000000Z",  # subset de 5
        "finrag_chunks_0123456789ab_bge-m3_d1e2f3",  # sin sufijo temporal
    ],
)
def test_parse_collection_name_ajeno(nombre: str) -> None:
    """Devuelve ``None`` para nombres que no son colecciones versionadas."""
    assert parse_collection_name(nombre) is None


# --- Tests añadidos en bucle de auditoría (P1-1, P1-2, P1-3, P1-7) ---


def test_rollback_dos_veces_con_keep_previous_1_falla(chunks_path: Path, tmp_path: Path) -> None:
    """P1-1: dos rollbacks seguidos con ``keep_previous=1`` no hacen roll-forward."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    c1 = build_index(
        client, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    ).collection
    build_index(
        client,
        chunks_path,
        FakeEmbedder(dim=8),
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    assert rollback(client, alias=ALIAS) == c1
    with pytest.raises(RuntimeError, match="no hay colección anterior"):
        rollback(client, alias=ALIAS)


def test_rollback_cronologico_con_keep_previous_2(chunks_path: Path, tmp_path: Path) -> None:
    """P1-1: con ``keep_previous=2`` y C1 < C2 < C3, retrocede C3 → C2 → C1 → error."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    embedder = FakeEmbedder(dim=8)

    c1 = build_index(
        client, chunks_path, embedder, alias=ALIAS, cache_dir=cache_dir, keep_previous=2, now=_T0
    ).collection
    c2 = build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        keep_previous=2,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    ).collection
    build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        keep_previous=2,
        now=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
    )

    assert rollback(client, alias=ALIAS) == c2
    assert rollback(client, alias=ALIAS) == c1
    with pytest.raises(RuntimeError, match="no hay colección anterior"):
        rollback(client, alias=ALIAS)


class _UnderscoreEmbedder(FakeEmbedder):
    model_name = "org/modelo_con_guion_bajo"


def test_modelo_con_guion_bajo_build_poda_y_rollback(chunks_path: Path, tmp_path: Path) -> None:
    """P1-2: un modelo con ``_`` sanitiza el slug y soporta ``build_index``, poda y ``rollback``."""
    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    embedder = _UnderscoreEmbedder(dim=8)

    c1 = build_index(
        client, chunks_path, embedder, alias=ALIAS, cache_dir=cache_dir, now=_T0
    ).collection
    c2 = build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    ).collection
    c3 = build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=cache_dir,
        force=True,
        now=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
    ).collection

    assert "modelo-con-guion-bajo" in c3
    assert parse_collection_name(c3) is not None
    assert not client.collection_exists(c1)  # podada con keep_previous=1
    assert rollback(client, alias=ALIAS) == c2


def test_collection_prefix_slug_vacio_lanza_value_error() -> None:
    """P1-2: un nombre de modelo sin caracteres válidos lanza ``ValueError``."""
    with pytest.raises(ValueError, match="slug válido"):
        collection_prefix("a" * 64, "org/___", "d1e2f3")


class _ClientWrapper:
    """Envuelve ``QdrantClient`` para inyectar fallos en carga, conteo, borrado o alias."""

    def __init__(
        self,
        inner: QdrantClient,
        *,
        wrong_count_after_upsert: bool = False,
        fail_upsert: bool = False,
        fail_delete: bool = False,
        timeout_after_alias_switch: bool = False,
    ) -> None:
        self._inner = inner
        self._wrong_count = wrong_count_after_upsert
        self._fail_upsert = fail_upsert
        self._fail_delete = fail_delete
        self._timeout_after_alias = timeout_after_alias_switch
        self._upserted = False

    def __getattr__(self, name: str):
        return getattr(self._inner, name)

    def upsert(self, collection_name: str, points, **kwargs):
        if self._fail_upsert:
            raise RuntimeError("fallo simulado en upsert")
        self._upserted = True
        return self._inner.upsert(collection_name, points, **kwargs)

    def count(self, collection_name: str, **kwargs):
        res = self._inner.count(collection_name, **kwargs)
        if self._wrong_count and self._upserted:
            res.count = max(0, res.count - 1)
        return res

    def delete_collection(self, collection_name: str, **kwargs):
        if self._fail_delete:
            raise RuntimeError("fallo simulado en delete_collection")
        return self._inner.delete_collection(collection_name, **kwargs)

    def update_collection_aliases(self, change_aliases_operations, **kwargs):
        res = self._inner.update_collection_aliases(change_aliases_operations, **kwargs)
        if self._timeout_after_alias:
            raise TimeoutError("timeout simulado tras conmutar el alias")
        return res


def test_cleanup_conteo_erroneo_en_qdrant(chunks_path: Path, tmp_path: Path) -> None:
    """P1-3a: si ``count()`` tras ``upsert`` no coincide, borra la colección y deja el alias."""
    raw = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    bueno = build_index(
        raw, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )
    antes = {c.name for c in raw.get_collections().collections}

    wrapped = _ClientWrapper(raw, wrong_count_after_upsert=True)
    with pytest.raises(RuntimeError, match="conteo de la colección nueva"):
        build_index(
            wrapped,  # type: ignore[arg-type]
            chunks_path,
            FakeEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=cache_dir,
            force=True,
            now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        )

    assert _alias_a(raw, ALIAS) == bueno.collection
    assert {c.name for c in raw.get_collections().collections} == antes


def test_cleanup_fallo_upsert_y_fallo_delete_no_oculta_error(
    chunks_path: Path, tmp_path: Path
) -> None:
    """P1-3b/c: fallo en ``upsert`` borra huérfana; si ``delete`` falla, propaga el original."""
    raw = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    bueno = build_index(
        raw, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0
    )
    antes = {c.name for c in raw.get_collections().collections}

    # (b) upsert falla, delete limpia
    wrapped_ok = _ClientWrapper(raw, fail_upsert=True)
    with pytest.raises(RuntimeError, match="fallo simulado en upsert"):
        build_index(
            wrapped_ok,  # type: ignore[arg-type]
            chunks_path,
            FakeEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=cache_dir,
            force=True,
            now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        )
    assert _alias_a(raw, ALIAS) == bueno.collection
    assert {c.name for c in raw.get_collections().collections} == antes

    # (c) upsert falla y delete_collection también falla → propaga el error de upsert
    wrapped_fail_del = _ClientWrapper(raw, fail_upsert=True, fail_delete=True)
    with pytest.raises(RuntimeError, match="fallo simulado en upsert"):
        build_index(
            wrapped_fail_del,  # type: ignore[arg-type]
            chunks_path,
            FakeEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=cache_dir,
            force=True,
            now=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
        )
    assert _alias_a(raw, ALIAS) == bueno.collection


def test_timeout_tras_conmutar_alias_no_borra_coleccion_activa(
    chunks_path: Path, tmp_path: Path
) -> None:
    """P1-3: si ``update_collection_aliases`` falla tras conmutar, no borra la colección activa."""
    raw = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"
    build_index(raw, chunks_path, FakeEmbedder(dim=8), alias=ALIAS, cache_dir=cache_dir, now=_T0)

    wrapped = _ClientWrapper(raw, timeout_after_alias_switch=True)
    with pytest.raises(TimeoutError, match="timeout simulado"):
        build_index(
            wrapped,  # type: ignore[arg-type]
            chunks_path,
            FakeEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=cache_dir,
            force=True,
            now=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        )

    activa = _alias_a(raw, ALIAS)
    assert activa is not None
    assert raw.collection_exists(activa)


def test_keep_previous_negativo_lanza_value_error(chunks_path: Path, tmp_path: Path) -> None:
    """P1-7: ``keep_previous < 0`` falla rápido con ``ValueError``."""
    client = QdrantClient(":memory:")
    with pytest.raises(ValueError, match="keep_previous"):
        build_index(
            client,
            chunks_path,
            FakeEmbedder(dim=8),
            alias=ALIAS,
            cache_dir=tmp_path / "cache",
            keep_previous=-1,
            now=_T0,
        )
